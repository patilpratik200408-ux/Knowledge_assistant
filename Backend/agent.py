from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage

from ragpipeline import llm, search_documents, list_documents
import chromadb


SYSTEM_PROMPT = '''
You are an Enterprise Knowledge Assistant.
You help users with their uploaded PDF documents.

Rules:
- For document questions, always use the tools.
- Use search_documents for normal questions.
- Use list_documents when users ask about uploaded files.
- Use summarize_document to summarize a file.
- Use compare_documents to compare two files.
- You can use multiple tools if needed.
- Mention the file name used for the answer.
- Keep answers short and clear.
- If the answer is not available, reply exactly:
  Answer Not found in given context.
- Never answer document questions using your own knowledge.
- For greetings or thanks, respond naturally without searching documents.
'''

MAX_STEPS = 5


def make_tools(user_id, used_sources):

    # Check available PDF files
    def my_files():
        return list_documents(user_id)

    # Check whether file exists
    def file_missing(file_name):

        files = my_files()

        if file_name not in files:
            return 'File "' + file_name + '" not found. Available files: ' + ', '.join(files)

        return None

    # Search tool
    @tool
    def search_documents(query: str, file_name: str = '') -> str:
        """Search uploaded PDF documents. Give an exact file name to search one PDF."""

        if file_name:
            error = file_missing(file_name)

            if error:
                return error

        results = search_documents_function(
            user_id,
            query,
            file_name,
            top_k=4
        )

        if not results:
            return 'No matching content found.'

        parts = []

        for chunk in results:

            source = chunk['metadata']['source']
            page = chunk['metadata'].get('page_number', 'Unknown')

            used_sources.add(source)

            parts.append(
                '[' + source + ', Page ' + str(page) + ']\n' +
                chunk['content']
            )

        return '\n\n'.join(parts)

    # List documents tool
    @tool
    def list_documents_tool() -> str:
        """List all PDF documents uploaded by the user."""

        files = my_files()

        return ', '.join(files) if files else 'No documents uploaded yet.'

    # Summarize document tool
    @tool
    def summarize_document(file_name: str) -> str:
        """Summarize one PDF document using its exact file name."""

        error = file_missing(file_name)

        if error:
            return error

        # Search relevant chunks from ChromaDB
        results = search_documents_function(
            user_id,
            'Provide an overview and main points of this document',
            file_name,
            top_k=8
        )

        if not results:
            return 'No content found in this document.'

        full_text = '\n'.join(
            chunk['content'] for chunk in results
        )

        used_sources.add(file_name)

        summary = llm.invoke(
            'Summarize this document in 5-6 clear bullet points:\n\n'
            + full_text
        )

        return summary.content

    # Compare documents tool
    @tool
    def compare_documents(file_1: str, file_2: str, topic: str) -> str:
        """Compare a topic from two PDF documents using their exact file names."""

        for name in [file_1, file_2]:

            error = file_missing(name)

            if error:
                return error

        result_1 = search_documents_function(
            user_id, topic, file_1, top_k=4
        )

        result_2 = search_documents_function(
            user_id, topic, file_2, top_k=4
        )

        used_sources.add(file_1)
        used_sources.add(file_2)

        text_1 = '\n'.join(
            chunk['content'] for chunk in result_1
        )

        text_2 = '\n'.join(
            chunk['content'] for chunk in result_2
        )

        return (
            '--- ' + file_1 + ' ---\n' + text_1 +
            '\n\n--- ' + file_2 + ' ---\n' + text_2
        )

    return [
        search_documents,
        list_documents_tool,
        summarize_document,
        compare_documents
    ]


# Import search function with separate name
from ragpipeline import search_documents as search_documents_function


# ---------- Run Agent ----------

def run_agent(question, history, user_id):

    used_sources = set()

    tools = make_tools(user_id, used_sources)

    tools_by_name = {
        t.name: t for t in tools
    }

    llm_with_tools = llm.bind_tools(tools)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT)
    ]

    # Add previous chat history
    for m in history[-6:]:

        if m['role'] == 'user':
            messages.append(
                HumanMessage(content=m['content'])
            )
        else:
            messages.append(
                AIMessage(content=m['content'])
            )

    messages.append(
        HumanMessage(content=question)
    )

    print('\nQuestion:', question)

    # ReAct loop
    for step in range(MAX_STEPS):

        response = llm_with_tools.invoke(messages)

        messages.append(response)

        # If no tool is needed, return final answer
        if not response.tool_calls:

            answer = response.content

            sources = [
                {'source': name}
                for name in sorted(used_sources)
            ]

            if 'Answer Not found' in answer:
                sources = []

            print('Final answer ready')

            return answer, sources

        # Execute requested tools
        for call in response.tool_calls:

            print(
                'Step', step + 1,
                'Tool:', call['name'],
                call['args']
            )

            try:
                result = tools_by_name[call['name']].invoke(
                    call['args']
                )

            except Exception as e:
                result = 'Tool error: ' + str(e)

            messages.append(
                ToolMessage(
                    content=str(result),
                    tool_call_id=call['id']
                )
            )

    return 'Sorry, I could not complete this request. Please ask in a simpler way.', []
