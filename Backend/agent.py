from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage

from Backend.ragpipeline import llm, collection


SYSTEM_PROMPT = '''
You are an Enterprise Knowledge Assistant. You help the user with the PDF
documents they have uploaded.

Rules:
- For any question about documents, use the tools. Never answer from your own knowledge.
- Use search_documents for normal questions.
- Use list_documents when the user asks which files they have, or when you need exact file names.
- Use summarize_document when the user asks for a summary of a file.
- Use compare_documents when the user wants to compare two files.
- You can use more than one tool, one after another, if needed.
- Mention the file name the answer came from.
- Keep answers short and clear.
- If the tools do not give the answer, reply exactly: "Answer Not found in given context".
-- Never answer from your own general knowledge, even if you know the answer.
  Answer only from what the tools returned.
- For greetings or thanks, call list_documents first and then reply normally.
'''

MAX_STEPS = 5


def make_tools(user_id, used_sources):
    """
    user_id code madhun yeto, LLM kadun nahi.
    Tyamule agent fakt login zalelya user chech documents vachu shakto.
    """

    def user_filter(file_name=''):
        if file_name:
            return {'$and': [{'user_id': user_id}, {'source': file_name}]}
        return {'user_id': user_id}

    def my_files():
        metas = collection.get(where={'user_id': user_id}, include=['metadatas'])['metadatas']
        return sorted(set(m['source'] for m in metas))

    def file_missing(file_name):
        files = my_files()
        if file_name not in files:
            return 'File "' + file_name + '" not found. Available files: ' + ', '.join(files)
        return None

    def search(query, file_name='', k=4):
        result = collection.query(
            query_texts=[query],
            n_results=k,
            where=user_filter(file_name)
        )

        parts = []
        for text, meta in zip(result['documents'][0], result['metadatas'][0]):
            used_sources.add(meta['source'])
            parts.append('[' + meta['source'] + ']\n' + text)

        return '\n\n'.join(parts) if parts else 'No matching content found.'

    @tool
    def search_documents(query: str, file_name: str = '') -> str:
        """Search the user's documents for content related to the query.
        Leave file_name empty to search all files, or give an exact file name to search one file."""
        if file_name and file_missing(file_name):
            return file_missing(file_name)
        return search(query, file_name)

    @tool
    def list_documents() -> str:
        """List the names of all PDF files the user has uploaded."""
        files = my_files()
        return ', '.join(files) if files else 'The user has not uploaded any documents yet.'

    @tool
    def summarize_document(file_name: str) -> str:
        """Create a summary of one complete document. Needs the exact file name."""
        if file_missing(file_name):
            return file_missing(file_name)

        data = collection.get(where=user_filter(file_name), include=['documents'])

        # Chunks la tyanchya kramane laav (id cha shevat: _c0, _c1, ...)
        pairs = sorted(zip(data['ids'], data['documents']),
                       key=lambda p: int(p[0].rsplit('_c', 1)[1]))
        full_text = '\n'.join(text for _, text in pairs)[:12000]

        used_sources.add(file_name)

        summary = llm.invoke(
            'Summarize this document in 5-6 clear bullet points:\n\n' + full_text
        )
        return summary.content

    @tool
    def compare_documents(file_1: str, file_2: str, topic: str) -> str:
        """Get content about a topic from two different files so they can be compared.
        Needs exact file names of both files."""
        for name in [file_1, file_2]:
            if file_missing(name):
                return file_missing(name)

        return ('--- ' + file_1 + ' ---\n' + search(topic, file_1, k=3) +
                '\n\n--- ' + file_2 + ' ---\n' + search(topic, file_2, k=3))

    return [search_documents, list_documents, summarize_document, compare_documents]


def run_agent(question, history, user_id):
    """
    ReAct loop: LLM vichar karto -> tool vaparto -> result baghto -> parat vichar karto.
    Tool chi garaj sampli ki final answer deto.
    """
    used_sources = set()
    tools = make_tools(user_id, used_sources)
    tools_by_name = {t.name: t for t in tools}

    llm_first = llm.bind_tools(tools, tool_choice='required')
    llm_with_tools = llm.bind_tools(tools)
    messages = [SystemMessage(content=SYSTEM_PROMPT)]
    for m in history[-6:]:
        if m['role'] == 'user':
            messages.append(HumanMessage(content=m['content']))
        else:
            messages.append(AIMessage(content=m['content']))
    messages.append(HumanMessage(content=question))

    print('\n❓ Question:', question)

    for step in range(MAX_STEPS):

        response = llm_with_tools.invoke(messages)
        messages.append(response)

        # Tool chi garaj nahi -> he final answer
        if not response.tool_calls:
            answer = response.content
            sources = [{'source': s} for s in sorted(used_sources)]

            if 'Answer Not found' in answer:
                sources = []

            print('✅ Final answer ready')
            return answer, sources

        # LLM ne sangitlele tools chalva
        for call in response.tool_calls:
            print('🔧 Step', step + 1, '-> Tool:', call['name'], call['args'])

            try:
                result = tools_by_name[call['name']].invoke(call['args'])
            except Exception as e:
                result = 'Tool error: ' + str(e)

            messages.append(ToolMessage(content=str(result), tool_call_id=call['id']))

    return 'Sorry, I could not complete this request. Please ask in a simpler way.', []
