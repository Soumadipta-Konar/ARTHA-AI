# ARTHA AI — Knowledge Graph Ontology & Security Boundaries

## 1. Purpose
The Knowledge Graph layer (`backend/app/graph/`) complements vector + BM25 retrieval in Hybrid GraphRAG by representing **typed product capabilities, specifications, warranty policies, competitive alternatives, and chunk provenance** in Neo4j AuraDB (with automatic local snapshot fallback when AuraDB is offline or unconfigured).

---

## 2. Node Labels & Confidentiality Classification

| Node Label | Visibility | Description |
|---|---|---|
| `Product` | **Public** | Marketplace hardware SKU, category, description, and public specs (`CYB-NEURO-X9`, etc.) |
| `Feature` | **Public** | Named capability or functional differentiator linked to a product |
| `Specification` | **Public** | Measurable specification key/value extracted from catalog/KB docs |
| `WarrantyPolicy` | **Public** | Enterprise SLA, replacement policy, coverage term |
| `CompetitorAlternative` | **Public** | Benchmark comparison note against external alternatives |
| `Document` | **Public** | Knowledge base document provenance (`doc_key`, title) |
| `EvidenceChunk` | **Public** | Indexed RAG text segment linked to vector/FTS store via `chunk_id` |
| `SellerPolicy` / `NegotiationRule` / `MarginConstraint` | **CONFIDENTIAL** | Server-only internal boundaries (`CONFIDENTIAL_NODE_LABELS`); never returned in `/api/graph/subgraph` or buyer GraphRAG facts |

---

## 3. Allowed Relationship Types (`ALLOWED_RELATIONSHIPS`)

Validated strictly by [ontology.py](file:///c:/Users/Soumadipta%20Konar/Desktop/Artha%20AI/backend/app/graph/ontology.py):
- `HAS_FEATURE`: `Product -> Feature`
- `HAS_SPECIFICATION`: `Product -> Specification`
- `COVERED_BY`: `Product -> WarrantyPolicy`
- `ALTERNATIVE_TO`: `Product -> CompetitorAlternative` / `Product`
- `SUPPORTED_BY`: `(Feature | Specification | WarrantyPolicy) -> EvidenceChunk`
- `PART_OF`: `EvidenceChunk -> Document`
- `GOVERNED_BY`: `Product -> SellerPolicy` *(Confidential — excluded from `PUBLIC_EXPLORER_RELS`)*

Unrecognized node labels or disallowed edge directions are rejected before graph insertion.

---

## 4. Cypher Safety & Retrieval Guardrails (`cypher_queries.py`)
1. **Read-Only Query Enforcement:** Buyer/RAG graph traversal uses parameterized Cypher templates verified to reject write/schema clauses (`CREATE`, `MERGE`, `DELETE`, `SET`, `REMOVE`, `DROP`, `CALL dbms`).
2. **Bounded Hop Depth:** Multi-hop expansion is capped (`1..2` hops) and result limits are bounded (`<= 200`) to prevent unbounded graph traversals or DoS.
3. **Confidential Edge/Node Stripping:** All public explorer routes (`GET /api/graph/subgraph`) and `HybridGraphRAGRetriever` filters verify `is_confidential != true` and exclude `CONFIDENTIAL_NODE_LABELS`.
4. **Prompt Injection Isolation:** Retrieved graph facts and RAG excerpts are enclosed inside `<retrieved_knowledge_context>` boundaries and sanitized via `sanitize_seller_secrets()`.
