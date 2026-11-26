
import logging

import streamlit as st

from rag import (
    prepare_rag_request,
    stream_answer
)

from memory import ConversationMemory
from guardrails import validate_input


# --------------------------------------------------
# 1. Logging Configuration
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# 2. Page Configuration
# --------------------------------------------------

st.set_page_config(
    page_title="Tamil Nadu Government Scheme Assistant",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded"
)


# --------------------------------------------------
# 3. Initialize Session State
# --------------------------------------------------

if "messages" not in st.session_state:

    st.session_state.messages = []


if "memory" not in st.session_state:

    st.session_state.memory = ConversationMemory()


# --------------------------------------------------
# 4. Clear Conversation
# --------------------------------------------------

def clear_chat():

    st.session_state.messages = []

    st.session_state.memory.clear()


# --------------------------------------------------
# 5. Sidebar
# --------------------------------------------------

with st.sidebar:

    st.title("⚙️ Settings")

    st.divider()

    retrieval_mode = st.radio(
        "Select Retrieval Mode",
        options=[
            "Vector RAG",
            "Graph RAG",
            "Hybrid RAG"
        ],
        index=2
    )

    modes = {
        "Vector RAG": "vector",
        "Graph RAG": "graph",
        "Hybrid RAG": "hybrid"
    }

    mode = modes[retrieval_mode]

    if mode == "vector":

        st.info(
            "Semantic similarity search "
            "using FAISS."
        )

    elif mode == "graph":

        st.info(
            "Knowledge graph retrieval "
            "using Neo4j."
        )

    else:

        st.info(
            "Combines FAISS vector search "
            "and Neo4j graph retrieval."
        )

    st.divider()

    st.button(
        "🗑️ Clear Conversation",
        on_click=clear_chat,
        use_container_width=True
    )

    st.divider()

    st.subheader("Conversation Memory")

    memory_count = len(
        st.session_state.memory.get_history()
    )

    memory_metric = st.empty()

    memory_metric.metric(
        "Stored Exchanges",
        memory_count
    )

    st.caption(
        "Remembers the latest five exchanges."
    )

    st.divider()

    st.subheader("Technology Stack")

    st.markdown("""
    - Python
    - Streamlit
    - OpenAI
    - LangChain
    - FAISS
    - Neo4j
    """)

    st.divider()

    st.caption(
        "AI-powered scheme information assistant. "
        "Not an official government application."
    )


# --------------------------------------------------
# 6. Main Page Header
# --------------------------------------------------

st.title("🏛️ Tamil Nadu Government Scheme Assistant")

st.markdown(
    "Discover government schemes, eligibility, "
    "benefits and application procedures."
)

st.caption(
    "Supports English and Tamil | "
    "Vector, Graph and Hybrid RAG"
)

st.warning(
    "Scheme information is based on collected "
    "government website data. Verify current "
    "eligibility, benefits and availability "
    "with official government sources."
)

st.divider()


# --------------------------------------------------
# 7. Display Retrieved Sources
# --------------------------------------------------

def display_sources(sources):

    if not sources:

        return

    with st.expander(
        f"📚 Retrieved Sources ({len(sources)})"
    ):

        for index, source in enumerate(
            sources, 1
        ):

            st.markdown(
                f"**{index}. {source['scheme_name']}**"
            )

            retrieved_by = ", ".join(
                source.get("retrieved_by", [])
            )

            st.caption(
                f"Retrieved By: {retrieved_by}"
            )

            source_url = source.get("source_url")

            if source_url:

                st.write(source_url)

            st.divider()


# --------------------------------------------------
# 8. Display Response Metadata
# --------------------------------------------------

def display_metadata(message):

    if message.get("mode"):

        st.caption(
            f"Retrieval Mode: "
            f"{message['mode'].upper()}"
        )

    if message.get("output_valid") is True:

        st.caption(
            "✓ Basic output validation passed"
        )

    elif message.get("output_valid") is False:

        st.warning(
            "The response could not be fully "
            "validated and was not saved "
            "in conversation memory."
        )

    standalone_question = message.get(
        "standalone_question"
    )

    if standalone_question:

        with st.expander("🔍 Search Details"):

            st.write(
                "Standalone Question:"
            )

            st.write(standalone_question)

            st.write(
                "Retrieved Schemes:",
                len(message.get("sources", []))
            )


# --------------------------------------------------
# 9. Welcome Message
# --------------------------------------------------

if not st.session_state.messages:

    with st.chat_message("assistant"):

        st.markdown("""
        ### Welcome! வணக்கம்!

        I can help you find information about
        Tamil Nadu government schemes.

        **You can ask questions such as:**

        - What training schemes are available for farmers?
        - What subsidies are available for small farmers?
        - How can I apply for farmer training schemes?
        - What schemes are available for women farmers?
        - விவசாயிகளுக்கு என்ன அரசு திட்டங்கள் உள்ளன?

        You can also ask follow-up questions.
        """)


# --------------------------------------------------
# 10. Display Existing Chat History
# --------------------------------------------------

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        if message["role"] == "assistant":

            display_metadata(message)

            if message.get("output_valid"):

                display_sources(
                    message.get("sources", [])
                )


# --------------------------------------------------
# 11. Accept User Input
# --------------------------------------------------

question = st.chat_input(
    "Ask about Tamil Nadu government schemes..."
)


if question is not None:

    # --------------------------------------------------
    # 12. Input Guardrails
    # --------------------------------------------------

    is_valid, result = validate_input(question)

    if not is_valid:

        st.warning(result)

        st.stop()

    question = result

    # --------------------------------------------------
    # 13. Save and Display User Question
    # --------------------------------------------------

    st.session_state.messages.append({
        "role": "user",
        "content": question
    })

    with st.chat_message("user"):

        st.markdown(question)

    # --------------------------------------------------
    # 14. Generate Assistant Response
    # --------------------------------------------------

    with st.chat_message("assistant"):

        try:

            # Prepare retrieval context
            with st.spinner(
                "Searching government schemes..."
            ):

                request = prepare_rag_request(
                    question=question,
                    mode=mode,
                    memory=st.session_state.memory
                )

            # Stream LLM response
            answer = st.write_stream(
                stream_answer(
                    request,
                    memory=st.session_state.memory
                )
            )

            output_valid = request.get(
                "output_valid",
                False
            )

            # ------------------------------------------
            # 15. Save Assistant Message
            # ------------------------------------------

            assistant_message = {
                "role": "assistant",
                "content": answer,
                "mode": mode,
                "standalone_question":
                    request["standalone_question"],
                "sources": request["sources"],
                "output_valid": output_valid
            }

            st.session_state.messages.append(
                assistant_message
            )

            # Display retrieval details
            display_metadata(
                assistant_message
            )

            # Display sources only if validation passed
            if output_valid:

                display_sources(
                    request["sources"]
                )

            # Update sidebar memory counter
            memory_metric.metric(
                "Stored Exchanges",
                len(
                    st.session_state.memory.get_history()
                )
            )

        # --------------------------------------------------
        # 16. Exception Handling
        # --------------------------------------------------

        except ValueError as error:

            logger.exception(
                "RAG request validation failed"
            )

            st.warning(
                "The request could not be processed. "
                "Please revise your question."
            )

        except Exception:

            logger.exception(
                "RAG response generation failed"
            )

            st.error(
                "Unable to process your request. "
                "Please try again."
            )
