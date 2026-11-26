
import argparse
import json
import os
import time
import traceback

from datetime import datetime, timezone

from config import (
    EVALUATION_MODEL,
    ANSWER_RELEVANCY_THRESHOLD,
    FAITHFULNESS_THRESHOLD,
    CONTEXTUAL_RELEVANCY_THRESHOLD,
    EVALUATION_DATA_PATH,
    EVALUATION_RESULTS_PATH
)

# Disable DeepEval telemetry
os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "YES"

from deepeval.test_case import LLMTestCase

from deepeval.metrics import (
    AnswerRelevancyMetric,
    FaithfulnessMetric,
    ContextualRelevancyMetric
)

from rag import (
    prepare_rag_request,
    stream_answer
)


# --------------------------------------------------
# 1. Retrieval Modes
# --------------------------------------------------

RETRIEVAL_MODES = [
    "vector",
    "graph",
    "hybrid"
]


# --------------------------------------------------
# 2. Load Evaluation Questions
# --------------------------------------------------

def load_evaluation_questions():

    with open(
        EVALUATION_DATA_PATH,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


# --------------------------------------------------
# 3. Create DeepEval Metrics
# --------------------------------------------------

def create_metrics():

    return {

        "answer_relevancy": AnswerRelevancyMetric(
            threshold=ANSWER_RELEVANCY_THRESHOLD,
            model=EVALUATION_MODEL,
            include_reason=True,
            async_mode=False
        ),

        "faithfulness": FaithfulnessMetric(
            threshold=FAITHFULNESS_THRESHOLD,
            model=EVALUATION_MODEL,
            include_reason=True,
            async_mode=False
        ),

        "contextual_relevancy": ContextualRelevancyMetric(
            threshold=CONTEXTUAL_RELEVANCY_THRESHOLD,
            model=EVALUATION_MODEL,
            include_reason=True,
            async_mode=False
        )
    }


# --------------------------------------------------
# 4. Generate RAG Response
# --------------------------------------------------

def generate_rag_response(question, mode):

    start_time = time.perf_counter()

    request = prepare_rag_request(
        question=question,
        mode=mode,
        memory=None
    )

    # Consume the streaming response
    answer = "".join(
        stream_answer(
            request,
            memory=None
        )
    )

    response_time = (
        time.perf_counter() - start_time
    )

    return {

        "question": question,

        "mode": mode,

        "answer": answer,

        "retrieval_context":
            request["retrieval_context"],

        "sources": request["sources"],

        "output_valid":
            request.get("output_valid", False),

        "response_time_seconds":
            round(response_time, 2)
    }


# --------------------------------------------------
# 5. Evaluate Individual Metric
# --------------------------------------------------

def evaluate_metric(metric, test_case):

    metric.measure(test_case)

    return {

        "score": round(
            float(metric.score),
            4
        ),

        "threshold": metric.threshold,

        "passed": bool(
            metric.is_successful()
        ),

        "reason": metric.reason
    }


# --------------------------------------------------
# 6. Evaluate Single Question
# --------------------------------------------------

def evaluate_question(question_data, mode):

    question = question_data["question"]

    print("\n" + "=" * 70)

    print(
        f"Question {question_data['id']}: "
        f"{question}"
    )

    print(
        f"Retrieval Mode: {mode.upper()}"
    )

    # Generate response
    response = generate_rag_response(
        question,
        mode
    )

    print(
        "Response Time:",
        response["response_time_seconds"],
        "seconds"
    )

    print(
        "Retrieved Schemes:",
        len(response["sources"])
    )

    # Reject invalid output
    if not response["output_valid"]:

        raise ValueError(
            "Generated response failed "
            "output validation."
        )

    if not response["retrieval_context"]:

        raise ValueError(
            "No retrieval context available "
            "for evaluation."
        )

    # Create DeepEval test case
    test_case = LLMTestCase(

        input=question,

        actual_output=response["answer"],

        retrieval_context=(
            response["retrieval_context"]
        )
    )

    metrics = create_metrics()

    metric_results = {}

    # Evaluate all three metrics
    for name, metric in metrics.items():

        print(
            f"\nEvaluating {name}..."
        )

        result = evaluate_metric(
            metric,
            test_case
        )

        metric_results[name] = result

        status = (
            "PASSED"
            if result["passed"]
            else "FAILED"
        )

        print(
            f"Score: {result['score']:.2f} "
            f"| Threshold: {result['threshold']:.2f} "
            f"| {status}"
        )

    all_passed = all(

        result["passed"]

        for result in metric_results.values()
    )

    return {

        "question_id": question_data["id"],

        "category": question_data["category"],

        "question": question,

        "mode": mode,

        "answer": response["answer"],

        "sources": response["sources"],

        "retrieval_context":
            response["retrieval_context"],

        "response_time_seconds":
            response["response_time_seconds"],

        "metrics": metric_results,

        "all_passed": all_passed,

        "status": "completed"
    }


# --------------------------------------------------
# 7. Calculate Summary
# --------------------------------------------------

def calculate_summary(results, modes):

    summary = {}

    metric_names = [

        "answer_relevancy",

        "faithfulness",

        "contextual_relevancy"
    ]

    for mode in modes:

        mode_results = [

            result

            for result in results

            if result["mode"] == mode
        ]

        completed = [

            result

            for result in mode_results

            if result["status"] == "completed"
        ]

        total = len(mode_results)

        completed_count = len(completed)

        passed_count = sum(

            result["all_passed"]

            for result in completed
        )

        mode_summary = {

            "total_questions": total,

            "completed_questions":
                completed_count,

            "error_count":
                total - completed_count,

            "passed_questions":
                passed_count,

            "pass_rate": round(

                (passed_count / total) * 100,

                2

            ) if total else 0
        }

        # Calculate average metric scores
        for metric_name in metric_names:

            scores = [

                result["metrics"][metric_name]["score"]

                for result in completed
            ]

            mode_summary[
                f"average_{metric_name}"
            ] = round(

                sum(scores) / len(scores),

                4

            ) if scores else None

        # Calculate average response time
        response_times = [

            result["response_time_seconds"]

            for result in completed
        ]

        mode_summary[
            "average_response_time_seconds"
        ] = round(

            sum(response_times)
            / len(response_times),

            2

        ) if response_times else None

        summary[mode] = mode_summary

    return summary


# --------------------------------------------------
# 8. Display Summary
# --------------------------------------------------

def format_score(value):

    return (
        f"{value:.2f}"
        if value is not None
        else "N/A"
    )


def print_summary(summary):

    print("\n" + "=" * 100)

    print("RAG EVALUATION SUMMARY")

    print("=" * 100)

    print(

        f"{'Mode':<10}"

        f"{'Answer Rel.':>14}"

        f"{'Faithfulness':>15}"

        f"{'Context Rel.':>15}"

        f"{'Avg Time(s)':>14}"

        f"{'Pass Rate':>12}"

        f"{'Errors':>8}"
    )

    print("-" * 100)

    for mode, result in summary.items():

        answer_score = format_score(
            result["average_answer_relevancy"]
        )

        faithfulness_score = format_score(
            result["average_faithfulness"]
        )

        context_score = format_score(
            result["average_contextual_relevancy"]
        )

        response_time = format_score(
            result["average_response_time_seconds"]
        )

        pass_rate = (
            f"{result['pass_rate']:.1f}%"
        )

        print(

            f"{mode.upper():<10}"

            f"{answer_score:>14}"

            f"{faithfulness_score:>15}"

            f"{context_score:>15}"

            f"{response_time:>14}"

            f"{pass_rate:>12}"

            f"{result['error_count']:>8}"
        )

    print("=" * 100)


# --------------------------------------------------
# 9. Save Evaluation Results
# --------------------------------------------------

def save_results(results, summary):

    report = {

        "evaluated_at":
            datetime.now(timezone.utc).isoformat(),

        "evaluation_model":
            EVALUATION_MODEL,

        "thresholds": {

            "answer_relevancy":
                ANSWER_RELEVANCY_THRESHOLD,

            "faithfulness":
                FAITHFULNESS_THRESHOLD,

            "contextual_relevancy":
                CONTEXTUAL_RELEVANCY_THRESHOLD
        },

        "summary": summary,

        "results": results
    }

    EVALUATION_RESULTS_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        EVALUATION_RESULTS_PATH,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=4
        )

    print(
        "\nEvaluation results saved to:"
    )

    print(EVALUATION_RESULTS_PATH)


# --------------------------------------------------
# 10. Run Evaluation
# --------------------------------------------------

def run_evaluation(modes, limit=None):

    questions = load_evaluation_questions()

    if limit is not None:

        questions = questions[:limit]

    results = []

    print("=" * 70)

    print("Tamil Nadu Government Scheme RAG Evaluation")

    print("=" * 70)

    print(
        "Evaluation Model:",
        EVALUATION_MODEL
    )

    print(
        "Questions:",
        len(questions)
    )

    print(
        "Modes:",
        ", ".join(modes)
    )

    print(
        "Total Test Cases:",
        len(questions) * len(modes)
    )

    for mode in modes:

        for question_data in questions:

            try:

                result = evaluate_question(
                    question_data,
                    mode
                )

                results.append(result)

            except Exception as error:

                print(
                    f"\nEvaluation Error: {error}"
                )

                traceback.print_exc()

                results.append({

                    "question_id":
                        question_data["id"],

                    "question":
                        question_data["question"],

                    "mode": mode,

                    "status": "error",

                    "error": str(error)
                })

            # Save after every test case
            summary = calculate_summary(
                results,
                modes
            )

            save_results(
                results,
                summary
            )

    summary = calculate_summary(
        results,
        modes
    )

    print_summary(summary)


# --------------------------------------------------
# 11. Command Line Arguments
# --------------------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser(

        description="Evaluate RAG retrieval modes"
    )

    parser.add_argument(

        "--mode",

        choices=[
            "vector",
            "graph",
            "hybrid",
            "all"
        ],

        default="all"
    )

    parser.add_argument(

        "--limit",

        type=int,

        default=None
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit <= 0:

        parser.error("--limit must be greater than zero")

    selected_modes = (

        RETRIEVAL_MODES

        if args.mode == "all"

        else [args.mode]
    )

    run_evaluation(

        modes=selected_modes,

        limit=args.limit
    )
