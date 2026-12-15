from langchain_groq import ChatGroq
from PyPDF2 import PdfReader
import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter
from dotenv import load_dotenv

load_dotenv()

# LLM
llm = ChatGroq(model='openai/gpt-oss-120b')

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


# ---------- PDF Processing (Memory Optimized) ----------

def process_pdfs(uploaded_files, file_names, user_id):

    results = []

    batch_size = 16

    for uploaded_file, file_name in zip(uploaded_files, file_names):

        reader = PdfReader(uploaded_file, strict=False)

        total_chunks = 0
        chunk_id = 0

        # Process one page at a time
        for page_number, page in enumerate(reader.pages, start=1):

            text = page.extract_text() or ''

            if not text.strip():
                del text
                continue

            # Create chunks for current page only
            chunks = splitter.split_text(text)

            # Insert chunks in small batches
            for i in range(0, len(chunks), batch_size):

                batch_chunks = chunks[i:i + batch_size]

                batch_ids = [
                    f"{user_id}_{file_name}_c{chunk_id + j}"
                    for j in range(len(batch_chunks))
                ]

                batch_metadatas = [
                    {
                        'source': file_name,
                        'user_id': user_id,
                        'page': page_number
                    }
                    for _ in batch_chunks
                ]

                collection.upsert(
                    documents=batch_chunks,
                    ids=batch_ids,
                    metadatas=batch_metadatas
                )

                chunk_id += len(batch_chunks)
                total_chunks += len(batch_chunks)

            # Release current page data
            del chunks
            del text

        results.append({
            'file': file_name,
            'chunks': total_chunks
        })

        del reader

    return results


# ---------- List Documents ----------

def list_documents(user_id):

    metas = collection.get(
        where={'user_id': user_id},
        include=['metadatas']
    )['metadatas']

    return sorted(set(m['source'] for m in metas))


# ---------- RAG Answer ----------

def get_answer(question, history, user_id):

    if not collection.get(
        where={'user_id': user_id},
        limit=1
    )['ids']:

        return (
            'First upload a PDF, then ask your question.',
            '',
            []
        )

    last_question = [
        m['content']
        for m in history
        if m['role'] == 'user'
    ][-1:]

    search_text = ' '.join(last_question + [question])

    result = collection.query(
        query_texts=[search_text],
        n_results=4,
        where={'user_id': user_id}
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

    You have to generate answer in 2 lines with respect to given context. Use
    chat history only to understand follow-up questions. If you dont find
    answer in given context, just reply "Answer Not found in given context".

    chat history:{}
    question:{}
    context:{}
    '''.format(chat_history, question, context)

    result = llm.invoke(prompt)

    if 'Answer Not found' in result.content:
        sources = []

    return (result.content, context, sources)