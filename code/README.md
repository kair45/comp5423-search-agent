# COMP5423 · Evidence Search

The same implementation supports validation, test prediction, interactive question answering and trajectory replay. DeepSeek-V4-Flash runs through SiliconFlow or Alibaba Cloud Model Studio. The three retrievers search a fixed local corpus.

## Run in this workspace

Open PowerShell 7 at the project root, containing `code`, `data` and `.env`.

    .\code\run.ps1 ui
    .\code\run.ps1 search "Cobalt mining and historical company mergers"
    .\code\run.ps1 read 5412 --focus "cultural activities"

The launcher prefers `.venv/gpu` and then `.venv`. The local GPU environment was verified with Python 3.11, PyTorch 2.8.0+cu128, Transformers 4.52.1 and Tokenizers 0.21.4, which differ from the versions pinned in `requirements.txt`. This environment is local and must be installed on a new machine. On Windows, the launcher sets `KMP_DUPLICATE_LIB_OK` to work around an OpenMP conflict between FAISS and PyTorch. The runtime identifies this as an unsupported compatibility setting.

`code/requirements-gpu.txt` records the direct dependency versions used in the local GPU environment. To recreate that environment with Python 3.11 and a compatible NVIDIA driver, create `.venv/gpu` and install that file. A fresh installation of this exact environment has not yet been verified end to end.

    py -3.11 -m venv .venv/gpu
    .\.venv\gpu\Scripts\python -m pip install -r code/requirements-gpu.txt

In the web interface, **Explore the collection** searches all three local indexes and opens source text without an API key. **Ask an agent** calls the configured model API. **Replay a run** displays answers, selected skills, evidence and calls from a real JSONL trajectory. The first CLI search loads the embedding models and may take some time.

## Model provider and API key

Create a UTF-8 `.env` in the project root from `code/.env.example`. Process environment variables take precedence over the file. Do not commit API keys. The configuration is read when a new question or batch starts.

- SiliconFlow, the default, uses `LLM_PROVIDER=siliconflow` and `SILICONFLOW_API_KEY`. The endpoint is `https://api.siliconflow.cn/v1` and the model is `deepseek-ai/DeepSeek-V4-Flash`.
- Alibaba Cloud Model Studio uses `LLM_PROVIDER=aliyun`, `DASHSCOPE_API_KEY`, `DASHSCOPE_WORKSPACE_ID` and `DASHSCOPE_REGION`. The default Beijing region is `cn-beijing`; Hong Kong uses `cn-hongkong`. The key must belong to the specified workspace and region. The configured compatible endpoint uses the model snapshot `deepseek-v4-flash-0731`.

[SiliconFlow API](https://docs.siliconflow.cn/docs/api/chat-completions-post) · [Alibaba Cloud Model Studio API](https://help.aliyun.com/zh/model-studio/deepseek-api)

## Set up a new environment and build indexes

Run the following from the extracted project root. An earlier build was tested with Python 3.10, PyTorch 2.5.1 with CUDA 12.1 and an NVIDIA RTX 3060 Laptop GPU with 6 GB. CPU execution is supported, with encoding speed depending on the machine. Install a suitable PyTorch build, then install the remaining dependencies.

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r code/requirements.txt
    Copy-Item code/.env.example .env
    pwsh -File code/fetch-public.ps1
    .\code\run.ps1 index bm25
    .\code\run.ps1 index qwen
    .\code\run.ps1 index e5 --windows 2 --batch-size 32

`fetch-public.ps1` downloads the course validation and test sets, seven Parquet corpus shards, both model weights and the public Qwen vectors at the revisions in `code/public-revisions.json`. It checks file sizes and upstream SHA-256 hashes where provided. Re-running it reuses completed files after an interruption. Large files are stored under `data`. BM25's intermediate database and E5's shards support interrupted builds. A completed BM25 index does not need to be rebuilt. Model weights, indexes and API keys are not distributed in the source package.

## Validation, prediction and reproduction

    .\code\run.ps1 ask "Your question" --trace runs/example.jsonl
    .\code\run.ps1 batch data/validation/validation.jsonl runs/smoke.jsonl --limit 1
    .\code\run.ps1 experiment data/validation/validation.jsonl runs/holdout --split holdout
    .\code\run.ps1 batch data/test.jsonl deliverables/test_prediction.jsonl
    .\code\run.ps1 verify data/test.jsonl deliverables/test_prediction.jsonl
    .\code\run.ps1 score data/validation/validation.jsonl runs/holdout/F.jsonl --split holdout

Use the same Python environment for the command line and interface. On non-Windows systems, invoke `python code/main.py` in place of `run.ps1`; PowerShell 7 can be used to download the public data.

Profile F is the default for batch, single-question and web answering. It combines the three retrievers, iterative control, evidence state and skills with an initial clue query and original-question query. Profile E is the original full configuration. A and B are single-turn baselines, C adds iteration, and D adds context management. The prediction runner ignores reference answers in input files; the separate validation scorer reads them.

Provider replies truncated by length are retained with their reported usage, and incomplete tool arguments are not executed. Complete requests beyond the budget return an error and count as calls. Checkpoints retain received work after API timeouts, missing usage, model errors or network failures. Re-run the same command to resume. Keep the configuration and index versions fixed for a run, and use a new output filename when they change. The completed batch is published as JSONL after all questions finish.

Batches run one question at a time by default. Set `$env:COMP5423_WORKERS='6'` in PowerShell to process six independent questions concurrently. Output remains in the input order. If the model produces a long explanatory draft, it makes a separate extraction call; both responses and their reported usage are recorded.

A response lost in transit may already have been billed by the provider. Local records can include only messages and usage actually received.

## Profiles F and G

Profile F merges the first model-proposed clue query with the original question. Later searches use new anchors proposed by the model. For each document, it selects two non-overlapping passages relevant to the clue and question, and may preserve an additional original-retriever passage on the first search. Results carry source URLs and original offsets. Final extraction prioritizes retained source evidence and preserves names, spelling and units. Profile E retains the earlier search and evidence-selection behavior.

Profile G is optional and can be selected with `--profile G`. It extends F with prompts to track returned documents and recent read positions, and to check all requested answer fields. Live web answering uses F. The replay view accepts JSONL generated by F, G or other profiles. Compare G under the desired question set and tool budget before choosing it.

## Code structure

| File | Purpose |
|---|---|
| `main.py`, `run.ps1` | Index construction, search, answering, experiments, scoring and prediction verification |
| `app.py` | Web interface, document reading and trajectory replay |
| `searchkit/store.py` | SQLite FTS5 BM25, compressed source text, source windows and offsets |
| `searchkit/dense.py`, `retrieval.py` | E5, Qwen3-Embedding, FAISS and RRF fusion |
| `searchkit/provider.py`, `agent.py` | Model API, three tools, structured evidence state and runtime skills |
| `searchkit/runs.py`, `diagnostics.py` | Checkpoints, six-field validation, exact match and passage coverage |
| `searchkit/clues.py` | Clue and original-question fusion, source passage selection and retained evidence |
| `skills/follow-clues`, `skills/resolve-entity` | Multi-hop clue following and entity disambiguation |
| `test_core.py` | Synthetic offline tests separate from test predictions |

    Set-Location code
    ..\.venv\Scripts\python -m unittest -v test_core
    ..\.venv\Scripts\python -c "from pathlib import Path; from searchkit.diagnostics import evaluate; evaluate(Path('../data'),Path('../data/validation/validation.jsonl'),Path('../runs/validation-retrieval'))"

## Data, methods and limitations

The corpus contains 100,195 documents. By default E5 indexes at most two windows per document, at the beginning and near the middle. This build produced 188,956 vectors on the original machine. Use `--windows 0` for overlapping windows across the full document. Qwen uses public document vectors and a local instruction-aware query encoder.

The unified `search` tool fuses document IDs from all three methods with RRF and returns source passages. `read_document` reads context by ID and position, while `load_skill` loads instructions at runtime. The three retrieval methods run inside one external search-tool call. The interface shows each method's rank contribution. The default budget is eight tool calls. Retrieval coverage is a diagnostic and does not replace normalized answer exact match.

[Fixed corpus](https://huggingface.co/datasets/Tevatron/browsecomp-plus-corpus) · [Upstream indexes and benchmark](https://github.com/texttron/BrowseComp-Plus) · [Course validation set](https://huggingface.co/datasets/HongruCai/COMP5423-BrowseComp-Plus-Val) · [Course test set](https://huggingface.co/datasets/HongruCai/COMP5423-BrowseComp-Plus-Test)
