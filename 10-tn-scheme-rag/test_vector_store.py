from vector_store import load_vector_store

vector_store = load_vector_store()

while True:

    question = input("\nEnter your question: ")

    if question.lower() == "exit":
        break

    if not question.strip():
        continue

    results = vector_store.similarity_search_with_score(
        question,
        k=3
    )

    for index, (document, score) in enumerate(results, 1):

        print("\n" + "=" * 60)

        print(f"Result: {index}")

        print(
            f"Scheme: {document.metadata['scheme_name']}"
        )

        print(f"Distance: {score:.4f}")

        print(
            f"Source: {document.metadata['source_url']}"
        )

        print("\nContent:")

        print(document.page_content)