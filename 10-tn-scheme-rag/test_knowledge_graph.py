
from knowledge_graph import graph_search


while True:

    question = input("\nEnter your question: ")

    if question.lower().strip() == "exit":
        break

    if not question.strip():
        continue

    results = graph_search(question, limit=5)

    if not results:
        print("No matching schemes found.")
        continue

    for index, result in enumerate(results, 1):

        scheme = result["scheme"]

        print("\n" + "=" * 60)

        print(f"Result: {index}")
        print(f"Scheme: {scheme['name']}")
        print(f"Department: {result['department']}")
        print(f"Beneficiary: {result['beneficiary']}")
        print(f"Benefit: {result['benefit']}")
        print(f"Funding: {result['funding']}")
        print(f"Score: {result['score']}")
        print(f"Description: {scheme.get('description', '')}")
        print(f"Source: {scheme['source_url']}")
