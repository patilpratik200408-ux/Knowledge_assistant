import os
import hmac
import hashlib
import datetime
from typing import List, Optional

import jwt
from dotenv import load_dotenv

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Form,
    HTTPException,
    Depends,
    Header
)

from pydantic import BaseModel

import db

from ragpipeline import process_pdfs, list_documents
from agent import run_agent

load_dotenv()

SECRET_KEY = os.getenv('JWT_SECRET', 'change-this-secret')

app = FastAPI(title='Enterprise Knowledge Assistant')

db.init_db()


class AuthRequest(BaseModel):
    username: str
    password: str


class SessionRequest(BaseModel):
    title: str = 'New chat'


class ChatRequest(BaseModel):
    session_id: int
    question: str


# ---------- Password and Token ----------

def hash_password(password, salt=None):

    salt = salt or os.urandom(16).hex()

    hashed = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode(),
        salt.encode(),
        100000
    ).hex()

    return salt + '$' + hashed


def check_password(password, stored_hash):

    salt = stored_hash.split('$')[0]

    return hmac.compare_digest(
        hash_password(password, salt),
        stored_hash
    )


def create_token(user_id, username):

    payload = {
        'user_id': user_id,
        'username': username,
        'exp': datetime.datetime.now(
            datetime.timezone.utc
        ) + datetime.timedelta(days=1)
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm='HS256'
    )


def get_current_user(authorization: str = Header(None)):

    if not authorization or not authorization.startswith('Bearer '):

        raise HTTPException(
            status_code=401,
            detail='Please login first'
        )

    try:

        return jwt.decode(
            authorization[7:],
            SECRET_KEY,
            algorithms=['HS256']
        )

    except jwt.PyJWTError:

        raise HTTPException(
            status_code=401,
            detail='Session expired, please login again'
        )


def check_session(session_id, user):

    if not db.session_belongs(session_id, user['user_id']):

        raise HTTPException(
            status_code=404,
            detail='Chat not found'
        )


# ---------- Health ----------

@app.get('/health')
def health():

    return {'status': 'ok'}


# ---------- Signup / Login ----------

@app.post('/signup')
def signup(req: AuthRequest):

    username = req.username.strip()

    if len(username) < 3 or len(req.password) < 6:

        raise HTTPException(
            status_code=400,
            detail='Username min 3 and password min 6 characters'
        )

    if db.get_user(username):

        raise HTTPException(
            status_code=400,
            detail='Username already exists'
        )

    user_id = db.create_user(
        username,
        hash_password(req.password)
    )

    return {
        'token': create_token(user_id, username),
        'username': username
    }


@app.post('/login')
def login(req: AuthRequest):

    user = db.get_user(req.username.strip())

    if not user or not check_password(
        req.password,
        user['password_hash']
    ):

        raise HTTPException(
            status_code=401,
            detail='Wrong username or password'
        )

    return {
        'token': create_token(user['id'], user['username']),
        'username': user['username']
    }


# ---------- Chat Sessions (MySQL) ----------

@app.post('/sessions')
def new_session(
    req: SessionRequest,
    user: dict = Depends(get_current_user)
):

    return {
        'session_id': db.create_session(
            user['user_id'],
            req.title[:60]
        )
    }


@app.get('/sessions')
def sessions(user: dict = Depends(get_current_user)):

    return {
        'sessions': db.list_sessions(user['user_id'])
    }


@app.get('/sessions/{session_id}/messages')
def messages(
    session_id: int,
    user: dict = Depends(get_current_user)
):

    check_session(session_id, user)

    return {
        'messages': db.get_messages(session_id)
    }


@app.delete('/sessions/{session_id}')
def delete_session(
    session_id: int,
    user: dict = Depends(get_current_user)
):

    check_session(session_id, user)

    db.delete_session(
        session_id,
        user['user_id']
    )

    return {
        'deleted': session_id
    }


# ---------- PDF Upload (Memory Optimized) ----------

@app.post('/upload')
async def upload(

    files: List[UploadFile] = File(...),

    session_id: Optional[int] = Form(None),

    user: dict = Depends(get_current_user)

):

    # Validate files
    for f in files:

        if not f.filename or not f.filename.lower().endswith('.pdf'):

            raise HTTPException(
                status_code=400,
                detail=str(f.filename) + ' is not a PDF'
            )

    if session_id:
        check_session(session_id, user)

    results = []

    # Process PDFs one by one
    for f in files:

        await f.seek(0)

        try:

            pdf_result = process_pdfs(
                [f.file],
                [f.filename],
                user['user_id']
            )

            results.extend(pdf_result)

        except Exception as e:

            raise HTTPException(
                status_code=400,
                detail=f'Error processing {f.filename}: {str(e)}'
            )

        finally:

            await f.close()

    # Save upload history
    if session_id:

        file_names = [f.filename for f in files]

        db.add_message(
            session_id,
            'user',
            '  '.join('📎 ' + name for name in file_names)
        )

        db.add_message(
            session_id,
            'assistant',
            'Upload was done.: ' + ', '.join(
                '**' + r['file'] + '** (' +
                str(r['chunks']) + ' chunks)'
                for r in results
            )
        )

    return {
        'uploaded': results
    }


# ---------- Documents ----------

@app.get('/documents')
def documents(user: dict = Depends(get_current_user)):

    return {
        'documents': list_documents(user['user_id'])
    }


# ---------- Chat ----------

@app.post('/chat')
def chat(
    req: ChatRequest,
    user: dict = Depends(get_current_user)
):

    if not req.question.strip():

        raise HTTPException(
            status_code=400,
            detail='Question empty'
        )

    check_session(req.session_id, user)

    history = db.get_messages(req.session_id)

    answer, sources = run_agent(
        req.question,
        history,
        user['user_id']
    )

    db.add_message(
        req.session_id,
        'user',
        req.question
    )

    db.add_message(
        req.session_id,
        'assistant',
        answer,
        sources
    )

    return {
        'answer': answer,
        'sources': sources
    }



# import io
# import os
# import hmac
# import hashlib
# import datetime
# from typing import List, Optional

# import jwt
# from dotenv import load_dotenv
# from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends, Header
# from pydantic import BaseModel

# import db
# from ragpipeline import read_pdfs, chunk_pdfs, list_documents
# from agent import run_agent
# load_dotenv()

# SECRET_KEY = os.getenv('JWT_SECRET', 'change-this-secret')

# app = FastAPI(title='Enterprise Knowledge Assistant')

# db.init_db()


# class AuthRequest(BaseModel):
#     username: str
#     password: str


# class SessionRequest(BaseModel):
#     title: str = 'New chat'


# class ChatRequest(BaseModel):
#     session_id: int
#     question: str


# # ---------- Password ani token ----------

# def hash_password(password, salt=None):

#     salt = salt or os.urandom(16).hex()
#     hashed = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000).hex()

#     return salt + '$' + hashed


# def check_password(password, stored_hash):

#     salt = stored_hash.split('$')[0]

#     return hmac.compare_digest(hash_password(password, salt), stored_hash)


# def create_token(user_id, username):

#     payload = {
#         'user_id': user_id,
#         'username': username,
#         'exp': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1)
#     }

#     return jwt.encode(payload, SECRET_KEY, algorithm='HS256')


# def get_current_user(authorization: str = Header(None)):

#     if not authorization or not authorization.startswith('Bearer '):
#         raise HTTPException(status_code=401, detail='Please login first')

#     try:
#         return jwt.decode(authorization[7:], SECRET_KEY, algorithms=['HS256'])
#     except jwt.PyJWTError:
#         raise HTTPException(status_code=401, detail='Session expired, please login again')


# def check_session(session_id, user):

#     if not db.session_belongs(session_id, user['user_id']):
#         raise HTTPException(status_code=404, detail='Chat not found')


# @app.get('/health')
# def health():

#     return {'status': 'ok'}


# # ---------- Signup / Login ----------

# @app.post('/signup')
# def signup(req: AuthRequest):

#     username = req.username.strip()

#     if len(username) < 3 or len(req.password) < 6:
#         raise HTTPException(status_code=400, detail='Username min 3 and password min 6 characters')

#     if db.get_user(username):
#         raise HTTPException(status_code=400, detail='Username already exists')

#     user_id = db.create_user(username, hash_password(req.password))

#     return {'token': create_token(user_id, username), 'username': username}


# @app.post('/login')
# def login(req: AuthRequest):

#     user = db.get_user(req.username.strip())

#     if not user or not check_password(req.password, user['password_hash']):
#         raise HTTPException(status_code=401, detail='Wrong username or password')

#     return {'token': create_token(user['id'], user['username']), 'username': user['username']}


# # ---------- Chat sessions (MySQL) ----------

# @app.post('/sessions')
# def new_session(req: SessionRequest, user: dict = Depends(get_current_user)):

#     return {'session_id': db.create_session(user['user_id'], req.title[:60])}


# @app.get('/sessions')
# def sessions(user: dict = Depends(get_current_user)):

#     return {'sessions': db.list_sessions(user['user_id'])}


# @app.get('/sessions/{session_id}/messages')
# def messages(session_id: int, user: dict = Depends(get_current_user)):

#     check_session(session_id, user)

#     return {'messages': db.get_messages(session_id)}


# @app.delete('/sessions/{session_id}')
# def delete_session(session_id: int, user: dict = Depends(get_current_user)):

#     check_session(session_id, user)

#     db.delete_session(session_id, user['user_id'])

#     return {'deleted': session_id}


# # ---------- PDFs (ChromaDB) ----------

# @app.post('/upload')
# async def upload(
#     files: List[UploadFile] = File(...),
#     session_id: Optional[int] = Form(None),
#     user: dict = Depends(get_current_user)
# ):

#     for f in files:
#         if not f.filename.lower().endswith('.pdf'):
#             raise HTTPException(status_code=400, detail=f.filename + ' is not a PDF')

#     if session_id:
#         check_session(session_id, user)

#     uploaded_files = [io.BytesIO(await f.read()) for f in files]
#     file_names = [f.filename for f in files]

#     pdf_texts = read_pdfs(uploaded_files, file_names)
#     results = chunk_pdfs(pdf_texts, user['user_id'])

#     if session_id:
#         db.add_message(session_id, 'user', '  '.join('📎 ' + name for name in file_names))
#         db.add_message(session_id, 'assistant', 'Upload was done.: ' + ', '.join(
#             '**' + r['file'] + '** (' + str(r['chunks']) + ' chunks)' for r in results
#         ))

#     return {'uploaded': results}


# @app.get('/documents')
# def documents(user: dict = Depends(get_current_user)):

#     return {'documents': list_documents(user['user_id'])}


# # ---------- Chat ----------

# @app.post('/chat')
# def chat(req: ChatRequest, user: dict = Depends(get_current_user)):

#     if not req.question.strip():
#         raise HTTPException(status_code=400, detail='Question empty')

#     check_session(req.session_id, user)

#     history = db.get_messages(req.session_id)

#     answer, sources = run_agent(req.question, history, user['user_id'])

#     db.add_message(req.session_id, 'user', req.question)
#     db.add_message(req.session_id, 'assistant', answer, sources)

#     return {'answer': answer, 'sources': sources}
