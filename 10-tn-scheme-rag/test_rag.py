import traceback
from rag import (
    prepare_rag_request,
    stream_answer
)

from memory import ConversationMemory
from guardrails import validate_input


# Create conversation memory
memory = ConversationMemory()


print("=" * 60)
print("Tamil Nadu Government Scheme RAG")
print("=" * 60)

print("\nAvailable Retrieval Modes:")
print("1. Vector RAG")
print("2. Graph RAG")
print("3. Hybrid RAG")

print("\nCommands:")
print("exit  - Close application")
print("clear - Clear conversation history")

modes = {
    "1": "vector",
    "2": "graph",
    "3": "hybrid"
}


# --------------------------------------------------
# 1. Select Retrieval Mode
# --------------------------------------------------

while True:

    choice = input(
        "\nSelect retrieval mode (1/2/3): "
    ).strip()

    if choice.lower() == "exit":

        raise SystemExit(0)

    if choice in modes:

        mode = modes[choice]

        break

    print("Invalid selection.")


print(f"\nSelected Mode: {mode.upper()}")


# --------------------------------------------------
# 2. Conversation Loop
# --------------------------------------------------

while True:

    question = input(
        "\nYou: "
    ).strip()

    # Exit command
    if question.lower() == "exit":

        print("Goodbye!")

        break

    # Clear conversation memory
    if question.lower() == "clear":

        memory.clear()

        print("Conversation history cleared.")

        continue

    # --------------------------------------------------
    # 3. Input Guardrails
    # --------------------------------------------------

    is_valid, result = validate_input(question)

    if not is_valid:

        print(f"\nValidation: {result}")

        continue

    question = result

    print("\nInput Validation: PASSED")

    try:

        # --------------------------------------------------
        # 4. Prepare RAG Request
        # --------------------------------------------------

        request = prepare_rag_request(
            question=question,
            mode=mode,
            memory=memory
        )

        print("\n" + "-" * 60)

        print(
            "Standalone Question:",
            request["standalone_question"]
        )

        print(
            "Retrieved Schemes:",
            len(request["sources"])
        )

        print("\nAssistant:\n")

        # --------------------------------------------------
        # 5. Stream Response
        # --------------------------------------------------

        for chunk in stream_answer(
            request,
            memory=memory
        ):

            print(
                chunk,
                end="",
                flush=True
            )

        # --------------------------------------------------
        # 6. Output Guardrails
        # --------------------------------------------------

        output_valid = request.get(
            "output_valid",
            False
        )

        print(
            "\n\nOutput Validation:",
            "PASSED" if output_valid else "FAILED"
        )

        if not output_valid:

            print(
                "\nThe generated response could not "
                "be fully validated."
            )

            print(
                "This response was not saved "
                "in conversation memory."
            )

        # --------------------------------------------------
        # 7. Display Retrieved Sources
        # --------------------------------------------------

        else:

            print("\nRetrieved Sources:")

            if not request["sources"]:

                print("No relevant sources found.")

            for index, source in enumerate(
                request["sources"], 1
            ):

                print(
                    f"\n{index}. {source['scheme_name']}"
                )

                print(
                    "Retrieved By:",
                    ", ".join(source["retrieved_by"])
                )

                print(
                    "URL:",
                    source["source_url"]
                )

        # --------------------------------------------------
        # 8. Display Conversation Memory
        # --------------------------------------------------

        print(
            "\nConversation Memory:",
            len(memory.get_history()),
            "exchange(s)"
        )

        print("-" * 60)

    # --------------------------------------------------
    # 9. Exception Handling
    # --------------------------------------------------

    except ValueError as error:

        print(f"\nValidation: {error}")

    except KeyboardInterrupt:

        print("\nResponse generation interrupted.")

    except Exception:

        print(f"\nError: {error}")
        traceback.print_exc()
