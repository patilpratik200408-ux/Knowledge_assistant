import os
import json

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

DB_NAME = os.getenv('MYSQL_DB', 'knowledge_assistant')

# TiDB connection configuration
DB_CONFIG = {
    'host': os.getenv('MYSQL_HOST', 'localhost'),
    'user': os.getenv('MYSQL_USER', 'root'),
    'password': os.getenv('MYSQL_PASSWORD', ''),
}


def init_db():

    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()

    cur.execute('CREATE DATABASE IF NOT EXISTS ' + DB_NAME)
    cur.execute('USE ' + DB_NAME)

    # Users table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(100) UNIQUE,
            password_hash VARCHAR(255),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Chat sessions table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT,
            title VARCHAR(255),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')

    # Chat messages table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id INT,
            role VARCHAR(20),
            content TEXT,
            sources TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
        )
    ''')

    conn.commit()
    cur.close()
    conn.close()


# Common database function
def run(query, params=(), fetch=False):

    conn = mysql.connector.connect(
        **DB_CONFIG,
        database=DB_NAME
    )

    cur = conn.cursor(dictionary=True)

    cur.execute(query, params)

    rows = cur.fetchall() if fetch else None

    conn.commit()
    last_id = cur.lastrowid

    cur.close()
    conn.close()

    return rows if fetch else last_id


# Users
def create_user(username, password_hash):

    return run(
        'INSERT INTO users (username, password_hash) VALUES (%s, %s)',
        (username, password_hash)
    )


def get_user(username):

    rows = run(
        'SELECT id, username, password_hash FROM users WHERE username = %s',
        (username,),
        fetch=True
    )

    return rows[0] if rows else None


# Chat sessions
def create_session(user_id, title):

    return run(
        'INSERT INTO chat_sessions (user_id, title) VALUES (%s, %s)',
        (user_id, title)
    )


def list_sessions(user_id):

    return run(
        'SELECT id, title FROM chat_sessions WHERE user_id = %s ORDER BY id DESC',
        (user_id,),
        fetch=True
    )


def session_belongs(session_id, user_id):

    rows = run(
        'SELECT id FROM chat_sessions WHERE id = %s AND user_id = %s',
        (session_id, user_id),
        fetch=True
    )

    return len(rows) > 0


def delete_session(session_id, user_id):

    run(
        'DELETE FROM chat_sessions WHERE id = %s AND user_id = %s',
        (session_id, user_id)
    )


# Chat messages
def add_message(session_id, role, content, sources=None):

    if sources is None:
        sources = []

    run(
        '''
        INSERT INTO chat_messages
        (session_id, role, content, sources)
        VALUES (%s, %s, %s, %s)
        ''',
        (session_id, role, content, json.dumps(sources))
    )


def get_messages(session_id):

    rows = run(
        '''
        SELECT role, content, sources
        FROM chat_messages
        WHERE session_id = %s
        ORDER BY id
        ''',
        (session_id,),
        fetch=True
    )

    for row in rows:
        row['sources'] = json.loads(row['sources'] or '[]')

    return rows
