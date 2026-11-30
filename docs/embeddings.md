# Archived local article-vector pilot

The reader uses title and redirect indexes and cited subject links. The pilot below is an optional, local experiment that was discontinued after the user limited distribution to data used by the atlas. Its vectors stayed on the data drive. The release and publication commands operate on the atlas package only. [Protocol disposition](../reports/embedding-extension.md)

The pilot represented a sampled article with a 384-coordinate vector from the published `sentence-transformers/all-MiniLM-L6-v2` checkpoint. Cosine similarity measures resemblance between the encoded texts under this model. [Model card and intended uses](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

## Inputs and computation

The input is the exact Wikipedia title, a newline, and its English plain-text introduction with whitespace normalized. An empty lead yields the title alone. Sensitive topics use the atlas's high-level reference text. Each distributed row contains the entire model input and its SHA-256. The preview uses the published catalog introduction. Full-corpus inputs use the extractor on a checksummed XML revision, so a later search-index enrichment cannot change an in-progress run. A different excerpt of the same revision has a different input hash. [Wikipedia snapshot](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports) · [Content attribution](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content)

The tokenizer adds BERT special tokens, truncates at 256 wordpieces including special tokens, and right-pads each batch. The encoder mean-pools hidden states over the attention mask, L2-normalizes in float32, then stores float16. The ONNX graph includes pooling so only the sentence vectors must cross the GPU boundary. Its input graph and tokenizer are pinned by SHA-256. GPU runs record the execution provider, adapter, runtime version, and batch size. [Pinned model card and pooling example](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/README.md) · [ONNX Runtime DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html)

## Reproduce

These PowerShell commands place the large assets on the designated data drive. Run in the repository after generating the catalog and starting the snapshot pipeline. The script declares pinned optional dependencies for uv.

```powershell
$dataRoot = 'D:/AI/knowledge-atlas-20261101'
$modelDir = "$dataRoot/embedding-tools/minilm"
$env:UV_CACHE_DIR = "$dataRoot/embedding-tools/uv"
hf download sentence-transformers/all-MiniLM-L6-v2 onnx/model.onnx tokenizer.json tokenizer_config.json config.json sentence_bert_config.json 1_Pooling/config.json README.md --revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41 --local-dir $modelDir
uv run --python 3.12 --script src/knowledge_atlas/embeddings.py preview --root $dataRoot --device dml
uv run --python 3.12 --script src/knowledge_atlas/embeddings.py articles --root $dataRoot --device dml --watch
```

The Windows command selects the NVIDIA adapter through DirectML. A CPU reference run can use `--device cpu`. The full build processes each audited source partition as it arrives. A restart reuses checksummed Parquet blocks whose source identity matches. A preview vector can be reused only when the canonical page ID, revision ID, and complete input hash match. Preview and full data are separate splits. Full-corpus totals count each page ID once.

## Files and verification

The release contains `preview/` and `articles/` Parquet files. Columns are `page_id`, `revision_id`, `title`, `input_text`, `input_sha256` and a fixed-length `embedding` vector. Open the exact source with `https://en.wikipedia.org/w/index.php?oldid=<revision_id>`. The model audit compares a padded batch and an overlength input against independent NumPy pooling of the original CPU graph. Stored coordinates must be finite and their unit-norm error must stay below 0.001. Each block is reopened to compare every page, revision, stored text, and hash with the input. Per-partition sorted ID digests must match the independently enumerated XML IDs. Counts, errors, timings, and the full-release flag are machine-generated in the manifests. [Apache Arrow fixed-size lists](https://arrow.apache.org/docs/python/generated/pyarrow.FixedSizeListArray.html) · [Wikimedia contributors and reuse](https://meta.wikimedia.org/wiki/Wikimedia_Attribution_Framework)
