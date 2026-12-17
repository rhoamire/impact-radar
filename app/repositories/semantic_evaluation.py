"""Semantic discovery evaluation metrics against ground-truth cases.

Port of SemanticEvaluationRepository.java.
"""

from psycopg import AsyncConnection

from app.schemas.candidates import SemanticEvaluationResult


async def evaluate(conn: AsyncConnection) -> SemanticEvaluationResult:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                (
                    SELECT COUNT(*)
                    FROM semantic_evaluation_cases ec
                    WHERE ec.relationship_exists = TRUE
                      AND EXISTS (
                          SELECT 1
                          FROM relationship_candidates rc
                          WHERE rc.source_file_id = ec.source_file_id
                            AND rc.target_file_id = ec.target_file_id
                            AND rc.suggested_relationship_type = ec.expected_relationship_type
                      )
                ) AS true_positives,
                (
                    SELECT COUNT(*)
                    FROM semantic_evaluation_cases ec
                    WHERE ec.relationship_exists = TRUE
                      AND NOT EXISTS (
                          SELECT 1
                          FROM relationship_candidates rc
                          WHERE rc.source_file_id = ec.source_file_id
                            AND rc.target_file_id = ec.target_file_id
                            AND rc.suggested_relationship_type = ec.expected_relationship_type
                      )
                ) AS false_negatives,
                (
                    SELECT COUNT(*)
                    FROM semantic_evaluation_cases ec
                    WHERE ec.relationship_exists = FALSE
                      AND EXISTS (
                          SELECT 1
                          FROM relationship_candidates rc
                          WHERE rc.source_file_id = ec.source_file_id
                            AND rc.target_file_id = ec.target_file_id
                            AND rc.suggested_relationship_type IS NOT NULL
                      )
                ) AS false_positives,
                (
                    SELECT COUNT(*)
                    FROM semantic_evaluation_cases ec
                    WHERE ec.relationship_exists = FALSE
                      AND EXISTS (
                          SELECT 1
                          FROM relationship_candidates rc
                          WHERE rc.source_file_id = ec.source_file_id
                            AND rc.target_file_id = ec.target_file_id
                            AND rc.suggested_relationship_type IS NULL
                      )
                ) AS unresolved_candidates
            """
        )
        row = await cur.fetchone()

    tp = int(row["true_positives"])
    fp = int(row["false_positives"])
    fn = int(row["false_negatives"])
    unresolved = int(row["unresolved_candidates"])

    precision = 0.0 if tp + fp == 0 else tp / (tp + fp)
    recall = 0.0 if tp + fn == 0 else tp / (tp + fn)
    f1 = 0.0 if precision + recall == 0.0 else (2.0 * precision * recall) / (precision + recall)

    return SemanticEvaluationResult(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        unresolved_candidates=unresolved,
        precision=precision,
        recall=recall,
        f1=f1,
    )
