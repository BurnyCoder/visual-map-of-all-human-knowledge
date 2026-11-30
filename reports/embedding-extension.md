# Search dataset extension · November 30, 2026

**Protocol disposition.** After a local pilot, the user limited external publication to representations the atlas actually uses. The atlas uses a title and alias index and link-based subject placement. This extension was withdrawn before publication of any vectors. The original proposal below records the sequence of decisions.

The user requested article embeddings after the original placement preregistration. This extension publishes reusable semantic vectors. It does not change the original placement predictors, cohort or primary outcome.

Before the first encoder run, fix the source as the November 1 article title and plain introduction, and fix the encoder as all-MiniLM-L6-v2 at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. An immutable row identifies its Wikipedia page, revision, exact input and content hash. Use one L2-normalized vector per input and the model's 256 wordpiece limit. [Model and pooling](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/blob/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/README.md)

Publish preview and complete coverage counts separately. Reopen the Parquet output to validate identities, vector dimension, finiteness, and normalization. Verify the completed output against the eligible source inventory before labelling it complete. Store the model and input policy in the published data card. [Reproduction](../docs/embeddings.md)
