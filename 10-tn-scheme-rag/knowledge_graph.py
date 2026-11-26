
import json
import re

from neo4j import GraphDatabase, RoutingControl

from config import (
    DATA_PATH,
    NEO4J_URI,
    NEO4J_USERNAME,
    NEO4J_PASSWORD,
    NEO4J_DATABASE
)


# --------------------------------------------------
# 1. Initialize Neo4j Driver
# --------------------------------------------------

def get_driver():

    return GraphDatabase.driver(
        NEO4J_URI,
        auth=(
            NEO4J_USERNAME,
            NEO4J_PASSWORD
        )
    )


# --------------------------------------------------
# 2. Load Scheme Data
# --------------------------------------------------

def load_schemes():

    with open(DATA_PATH, "r", encoding="utf-8") as file:
        schemes = json.load(file)

    if not schemes:
        raise ValueError("No scheme data available.")

    return schemes


# --------------------------------------------------
# 3. Create Uniqueness Constraints
# --------------------------------------------------

def create_constraints(driver):

    constraints = [
        """
        CREATE CONSTRAINT scheme_id_unique IF NOT EXISTS
        FOR (s:Scheme)
        REQUIRE s.id IS UNIQUE
        """,
        """
        CREATE CONSTRAINT department_name_unique IF NOT EXISTS
        FOR (d:Department)
        REQUIRE d.name IS UNIQUE
        """,
        """
        CREATE CONSTRAINT beneficiary_name_unique IF NOT EXISTS
        FOR (b:Beneficiary)
        REQUIRE b.name IS UNIQUE
        """,
        """
        CREATE CONSTRAINT benefit_name_unique IF NOT EXISTS
        FOR (b:Benefit)
        REQUIRE b.name IS UNIQUE
        """,
        """
        CREATE CONSTRAINT sponsor_name_unique IF NOT EXISTS
        FOR (s:Sponsor)
        REQUIRE s.name IS UNIQUE
        """,
        """
        CREATE CONSTRAINT funding_name_unique IF NOT EXISTS
        FOR (f:Funding)
        REQUIRE f.name IS UNIQUE
        """,
        """
        CREATE CONSTRAINT source_url_unique IF NOT EXISTS
        FOR (s:Source)
        REQUIRE s.url IS UNIQUE
        """
    ]

    for query in constraints:

        driver.execute_query(
            query,
            database_=NEO4J_DATABASE
        )

    print("Constraints created successfully.")


# --------------------------------------------------
# 4. Insert Scheme and Relationships
# --------------------------------------------------

def insert_scheme(driver, scheme):

    query = """
    MERGE (s:Scheme {id: $scheme.scheme_id})

    SET s += $scheme,
        s.name = $scheme.scheme_name

    WITH s

    OPTIONAL MATCH (s)-[r:MANAGED_BY|FOR|PROVIDES|
        SPONSORED_BY|HAS_FUNDING|HAS_SOURCE]->()

    DELETE r

    WITH DISTINCT s

    FOREACH (
        _ IN CASE
            WHEN coalesce($scheme.department, '') <> ''
            THEN [1] ELSE []
        END |

        MERGE (d:Department {
            name: $scheme.department
        })

        MERGE (s)-[:MANAGED_BY]->(d)
    )

    FOREACH (
        _ IN CASE
            WHEN coalesce($scheme.beneficiaries, '') <> ''
            THEN [1] ELSE []
        END |

        MERGE (b:Beneficiary {
            name: $scheme.beneficiaries
        })

        MERGE (s)-[:FOR]->(b)
    )

    FOREACH (
        _ IN CASE
            WHEN coalesce($scheme.benefit_type, '') <> ''
            THEN [1] ELSE []
        END |

        MERGE (b:Benefit {
            name: $scheme.benefit_type
        })

        MERGE (s)-[:PROVIDES]->(b)
    )

    FOREACH (
        _ IN CASE
            WHEN coalesce($scheme.sponsored_by, '') <> ''
            THEN [1] ELSE []
        END |

        MERGE (sp:Sponsor {
            name: $scheme.sponsored_by
        })

        MERGE (s)-[:SPONSORED_BY]->(sp)
    )

    FOREACH (
        _ IN CASE
            WHEN coalesce($scheme.funding_pattern, '') <> ''
            THEN [1] ELSE []
        END |

        MERGE (f:Funding {
            name: $scheme.funding_pattern
        })

        MERGE (s)-[:HAS_FUNDING]->(f)
    )

    MERGE (src:Source {
        url: $scheme.source_url
    })

    MERGE (s)-[:HAS_SOURCE]->(src)
    """

    driver.execute_query(
        query,
        scheme=scheme,
        database_=NEO4J_DATABASE
    )


# --------------------------------------------------
# 5. Build Knowledge Graph
# --------------------------------------------------

def build_knowledge_graph():

    schemes = load_schemes()

    print(f"Total schemes: {len(schemes)}")

    success_count = 0
    failed_count = 0

    with get_driver() as driver:

        driver.verify_connectivity()

        print("Neo4j connected successfully.")

        create_constraints(driver)

        for index, scheme in enumerate(schemes, 1):

            try:

                insert_scheme(driver, scheme)

                success_count += 1

                print(
                    f"[{index}/{len(schemes)}] "
                    f"{scheme['scheme_name']} - Success"
                )

            except Exception as error:

                failed_count += 1

                print(
                    f"[{index}/{len(schemes)}] "
                    f"{scheme.get('scheme_name', 'Unknown')} - Failed"
                )

                print(f"Error: {error}")

    print("\n" + "=" * 60)
    print("Knowledge Graph Ingestion Summary")
    print("=" * 60)

    print(f"Total schemes : {len(schemes)}")
    print(f"Successful    : {success_count}")
    print(f"Failed        : {failed_count}")

    if failed_count == 0:
        print("\nKnowledge graph created successfully.")
    else:
        print("\nKnowledge graph ingestion partially completed.")
        raise SystemExit(1)


# --------------------------------------------------
# 6. Extract Search Keywords
# --------------------------------------------------

def extract_keywords(question):

    stop_words = {
        "what", "which", "who", "where", "when",
        "how", "is", "are", "the", "a", "an",
        "for", "to", "of", "in", "me", "about",
        "available", "scheme", "schemes",
        "government", "tell", "can", "i",
        "and", "with", "under", "does", "do",
        "get", "please", "give"
    }

    keywords = [
        word
        for word in re.findall(r"\w+", question.lower())
        if word not in stop_words
        and len(word) > 2
    ]

    return list(dict.fromkeys(keywords))


# --------------------------------------------------
# 7. Knowledge Graph Search
# --------------------------------------------------

def graph_search(question, limit=5):

    keywords = extract_keywords(question)

    if not keywords:
        return []

    query = """
    MATCH (s:Scheme)

    OPTIONAL MATCH (s)-[:MANAGED_BY]->(d:Department)
    OPTIONAL MATCH (s)-[:FOR]->(b:Beneficiary)
    OPTIONAL MATCH (s)-[:PROVIDES]->(bt:Benefit)
    OPTIONAL MATCH (s)-[:SPONSORED_BY]->(sp:Sponsor)
    OPTIONAL MATCH (s)-[:HAS_FUNDING]->(f:Funding)

    WITH s, d, b, bt, sp, f,

    toLower(
        coalesce(s.name, '') + ' ' +
        coalesce(s.description, '') + ' ' +
        coalesce(d.name, '') + ' ' +
        coalesce(b.name, '') + ' ' +
        coalesce(bt.name, '') + ' ' +
        coalesce(sp.name, '') + ' ' +
        coalesce(f.name, '') + ' ' +
        coalesce(s.eligibility, '') + ' ' +
        coalesce(s.application_process, '')
    ) AS searchable_text

    WITH s, d, b, bt, sp, f,

    size([
        keyword IN $keywords
        WHERE searchable_text CONTAINS keyword
    ]) AS score

    WHERE score > 0

    RETURN
        properties(s) AS scheme,
        d.name AS department,
        b.name AS beneficiary,
        bt.name AS benefit,
        sp.name AS sponsor,
        f.name AS funding,
        score

    ORDER BY score DESC, s.name

    LIMIT $limit
    """

    with get_driver() as driver:

        records, _, _ = driver.execute_query(
            query,
            keywords=keywords,
            limit=limit,
            database_=NEO4J_DATABASE,
            routing_=RoutingControl.READ
        )

    return [record.data() for record in records]


# --------------------------------------------------
# 8. Execute Ingestion
# --------------------------------------------------

if __name__ == "__main__":

    build_knowledge_graph()
