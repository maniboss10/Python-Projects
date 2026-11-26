
import os
from urllib.parse import quote

import requests


BACKEND_API_URL = os.getenv(
    "BACKEND_API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

REQUEST_TIMEOUT = 30


def check_backend_health():
    try:
        response = requests.get(
            f"{BACKEND_API_URL}/api/health",
            timeout=5,
        )

        response.raise_for_status()

        return {
            "success": True,
            "data": response.json(),
        }

    except requests.RequestException as error:
        return {
            "success": False,
            "error": str(error),
        }


def create_collection():
    try:
        response = requests.post(
            f"{BACKEND_API_URL}/api/collections",
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        return {
            "success": True,
            "data": response.json(),
        }

    except requests.RequestException as error:
        return {
            "success": False,
            "error": str(error),
        }


def upload_documents(collection_id, uploaded_files):
    try:
        files = []

        for uploaded_file in uploaded_files:
            uploaded_file.seek(0)

            files.append(
                (
                    "files",
                    (
                        uploaded_file.name,
                        uploaded_file,
                        "application/pdf",
                    ),
                )
            )

        response = requests.post(
            (
                f"{BACKEND_API_URL}/api/collections/"
                f"{collection_id}/documents"
            ),
            files=files,
            timeout=120,
        )

        response.raise_for_status()

        return {
            "success": True,
            "data": response.json(),
        }

    except requests.RequestException as error:
        return {
            "success": False,
            "error": str(error),
        }


def get_error_message(error):
    response = getattr(error, "response", None)

    if response is not None:
        try:
            detail = response.json().get("detail")

            if isinstance(detail, str):
                return detail

            if detail is not None:
                return str(detail)

        except ValueError:
            pass

        return f"API returned HTTP {response.status_code}"

    return "Could not connect to the backend."

def create_vector_index(collection_id):
    try:
        response = requests.post(
            f"{BACKEND_API_URL}/api/collections/"
            f"{collection_id}/vector-index",
            timeout=300,
        )
        response.raise_for_status()

        return {
            "success": True,
            "data": response.json()
        }

    except requests.RequestException as error:
        return {
            "success": False,
            "error": get_error_message(error)
        }


def search_vectors(collection_id, question, top_k=5):
    try:
        response = requests.post(
            f"{BACKEND_API_URL}/api/collections/"
            f"{collection_id}/vector-search",
            json={
                "question": question,
                "top_k": top_k
            },
            timeout=120,
        )
        response.raise_for_status()

        return {
            "success": True,
            "data": response.json()
        }

    except requests.RequestException as error:
        return {
            "success": False,
            "error": get_error_message(error)
        }


def api_request(method, path, timeout=REQUEST_TIMEOUT, **kwargs):
    try:
        response = requests.request(
            method, f"{BACKEND_API_URL}/api{path}", timeout=timeout, **kwargs
        )
        response.raise_for_status()
        return {"success": True, "data": response.json()}
    except requests.RequestException as error:
        return {"success": False, "error": get_error_message(error)}


def check_neo4j_connection():
    return api_request("GET", "/graph/health")


def initialize_graph_schema():
    return api_request("POST", "/graph/initialize", timeout=120)


def sync_graph_collection(collection_id):
    return api_request("POST", f"/graph/collections/{collection_id}/sync", timeout=300)


def select_collection(collection_id):
    return api_request("GET", f"/collections/{quote(collection_id, safe='')}")


def build_knowledge_graph(collection_id):
    return api_request("POST", f"/graph/collections/{collection_id}/index", timeout=900)


def ask_pdf(collection_id, question, rag_type):
    return api_request(
        "POST",
        "/chat",
        timeout=180,
        json={"collection_id": collection_id, "question": question, "rag_type": rag_type},
    )
