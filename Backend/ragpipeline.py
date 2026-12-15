import os
import uuid

from langchain_groq import ChatGroq
from PyPDF2 import PdfReader
import chromadb

from google import genai
from google.genai import types

from langchain_text_splitters import RecursiveCharacterTextSplitter
from dotenv import load_dotenv

load_dotenv()

# Groq LLM
llm = ChatGroq(model='openai/gpt-oss-120b')

# Gemini Embedding API
gemini_client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

EMBEDDING_MODEL = "gemini-embedding-001"

# ChromaDB
client = chromadb.PersistentClient(path='./chroma_db')

collection = client.get_or_create_collection(
    'enterprise_knowledge'
)

# Text Splitter
splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200
)


# Generate Gemini Embeddings
def generate_embeddings(texts, task_type):

    response = gemini_client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=768
        )
    )

    return [item.values for item in response.embeddings]


# Read PDFs
def read_pdfs(uploaded_files, file_names):

    pdf_texts = []

    for uploaded_file, file_name in zip(uploaded_files, file_names):

        reader = PdfReader(uploaded_file)

        text = ''

        for page in reader.pages:
            text += page.extract_text() or ''

        pdf_texts.append({
            'file': file_name,
            'text': text
        })

    return pdf_texts


# Chunk PDFs and Store in ChromaDB
def chunk_pdfs(pdf_texts, user_id):

    results = []

    batch_size = 8

    for pdf in pdf_texts:

        chunks = splitter.split_text(pdf['text'])

        total_chunks = len(chunks)

        for i in range(0, total_chunks, batch_size):

            batch_chunks = chunks[i:i + batch_size]

            # Gemini document embeddings
            embeddings = generate_embeddings(
                batch_chunks,
                "RETRIEVAL_DOCUMENT"
            )

            batch_ids = [
                f"{user_id}_{uuid.uuid4()}"
                for _ in batch_chunks
            ]

            batch_metadatas = [
                {
                    'source': pdf['file'],
                    'user_id': str(user_id),
                    'chunk_index': i + j
                }
                for j in range(len(batch_chunks))
            ]

            collection.upsert(
                documents=batch_chunks,
                embeddings=embeddings,
                ids=batch_ids,
                metadatas=batch_metadatas
            )

        results.append({
            'file': pdf['file'],
            'chunks': total_chunks
        })

    return results


# List Uploaded Documents
def list_documents(user_id):

    metas = collection.get(
        where={'user_id': str(user_id)},
        include=['metadatas']
    )['metadatas']

    return sorted(set(m['source'] for m in metas))


# Search and Generate Answer
def get_answer(question, history, user_id):

    if not collection.get(
        where={'user_id': str(user_id)},
        limit=1
    )['ids']:

        return (
            'First upload a PDF, then ask your question.',
            '',
            []
        )

    # Previous question for follow-up context
    last_question = [
        m['content']
        for m in history
        if m['role'] == 'user'
    ][-1:]

    search_text = ' '.join(last_question + [question])

    # Gemini query embedding
    query_embedding = generate_embeddings(
        [search_text],
        "RETRIEVAL_QUERY"
    )[0]

    # ChromaDB similarity search
    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=4,
        where={'user_id': str(user_id)}
    )

    context = '\n\n'.join(result['documents'][0])

    sources = []

    for meta in result['metadatas'][0]:

        if {'source': meta['source']} not in sources:
            sources.append({'source': meta['source']})

    chat_history = '\n'.join(
        m['role'] + ': ' + m['content']
        for m in history[-6:]
    )

    prompt = '''
    I will provide you question, previous chat history and the context which
    may have answer of given question.

    You have to generate answer in 2 lines with respect to given context.
    Use chat history only to understand follow-up questions.

    If you dont find answer in given context, just reply
    "Answer Not found in given context".

    chat history:{}
    question:{}
    context:{}
    '''.format(chat_history, question, context)

    result = llm.invoke(prompt)

    if 'Answer Not found' in result.content:
        sources = []

    return (result.content, context, sources)