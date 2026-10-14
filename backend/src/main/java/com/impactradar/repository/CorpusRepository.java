package com.impactradar.repository;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import com.impactradar.scoring.CorpusDoc;

/**
 * Loads the current corpus (current version of every file plus its
 * embedded chunks) into memory for corpus-relative scoring.
 *
 * In-memory scoring is deliberate for the current scale (thousands of
 * chunks). Beyond that, the pair statistics should move to pgvector ANN
 * queries.
 */
@Repository
public class CorpusRepository {

    private final JdbcClient jdbcClient;

    public CorpusRepository(JdbcClient jdbcClient) {
        this.jdbcClient = jdbcClient;
    }

    public List<CorpusDoc> loadCurrentCorpus() {
        record Row(
                UUID fileId,
                String name,
                String docContent,
                int chunkIndex,
                String chunkContent,
                String embedding
        ) {
        }

        List<Row> rows = jdbcClient
                .sql("""
                        SELECT
                            f.id AS file_id,
                            f.name AS file_name,
                            fv.content AS doc_content,
                            dc.chunk_index,
                            dc.content AS chunk_content,
                            dc.embedding::text AS embedding
                        FROM document_chunks dc
                        JOIN file_versions fv
                            ON fv.id = dc.file_version_id
                           AND fv.is_current = TRUE
                        JOIN files f
                            ON f.id = fv.file_id
                        ORDER BY f.id, dc.chunk_index
                        """)
                .query((rs, n) -> new Row(
                        rs.getObject("file_id", UUID.class),
                        rs.getString("file_name"),
                        rs.getString("doc_content"),
                        rs.getInt("chunk_index"),
                        rs.getString("chunk_content"),
                        rs.getString("embedding")
                ))
                .list();

        Map<UUID, List<Row>> byFile = new LinkedHashMap<>();
        for (Row row : rows) {
            byFile.computeIfAbsent(row.fileId(), k -> new ArrayList<>()).add(row);
        }

        List<CorpusDoc> docs = new ArrayList<>();
        for (List<Row> fileRows : byFile.values()) {
            Row first = fileRows.get(0);
            List<CorpusDoc.Chunk> chunks = fileRows.stream()
                    .map(r -> new CorpusDoc.Chunk(
                            r.chunkIndex(),
                            r.chunkContent(),
                            parseVector(r.embedding())
                    ))
                    .toList();
            docs.add(new CorpusDoc(first.fileId(), first.name(), first.docContent(), chunks));
        }
        return docs;
    }

    /**
     * Cheap identity of the current corpus: changes whenever a current
     * version, its name, or any of its chunks changes. Lets callers reuse an
     * expensive profile until something is actually re-indexed.
     */
    public String fingerprint() {
        return jdbcClient
                .sql("""
                        SELECT COALESCE(
                            md5(string_agg(
                                f.name || '|' || fv.id::text || '|'
                                    || dc.chunk_index || '|' || dc.content_hash,
                                ',' ORDER BY fv.id, dc.chunk_index
                            )),
                            'empty'
                        )
                        FROM document_chunks dc
                        JOIN file_versions fv
                            ON fv.id = dc.file_version_id
                           AND fv.is_current = TRUE
                        JOIN files f
                            ON f.id = fv.file_id
                        """)
                .query(String.class)
                .single();
    }

    /** pgvector text form: [0.1,0.2,...] */
    static float[] parseVector(String text) {
        String body = text.trim();
        if (body.startsWith("[")) {
            body = body.substring(1);
        }
        if (body.endsWith("]")) {
            body = body.substring(0, body.length() - 1);
        }
        String[] parts = body.split(",");
        float[] vector = new float[parts.length];
        for (int i = 0; i < parts.length; i++) {
            vector[i] = Float.parseFloat(parts[i].trim());
        }
        return vector;
    }
}
