from neo4j import GraphDatabase

from config import (
    NEO4J_URI,
    NEO4J_USERNAME,
    NEO4J_PASSWORD,
    NEO4J_DATABASE
)

with GraphDatabase.driver(
    NEO4J_URI,
    auth=(NEO4J_USERNAME, NEO4J_PASSWORD)
) as driver:

    driver.verify_connectivity()

    records, _, _ = driver.execute_query(
        "RETURN 'Neo4j Connected Successfully' AS message",
        database_=NEO4J_DATABASE
    )

    print(records[0]["message"])