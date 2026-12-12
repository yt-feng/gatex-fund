# Daily complete editions

The complete-edition pipeline is separate from generic intelligence intake and
uses only the verified source identity authorized by the site owner. The source
archive remains sealed. Provider names, article bodies, translations, prompts
and delivery responses are not written to Git history or public Action artifacts.

`scheduled-snapshot` durably queues each newly archived approved source before
advancing its archive checkpoint. An unsuccessful enqueue leaves the checkpoint
unchanged, so a subsequent archive run can replay it idempotently. The enabled
publication workflow runs after a successful primary snapshot and at 04:15 UTC
every day. It also supports manual runs with a bounded edition count.

Historical editions use the separate
`.github/workflows/technology-frontiers-historical-backfill.yml` workflow. It
starts from the sealed `source-a` TikHub identity, fetches a bounded page of
complete article bodies, queues each source through the same Technology
Frontiers endpoint, and advances an encrypted cursor only after every queue
operation succeeds. The workflow runs daily at 03:30 UTC so the 04:15 UTC
publisher can translate and render the queued page. A failed page is replayed
with the same identity and content; no article is marked seen before the queue
has durably accepted it. Manual `dry-run` is available for collector checks.
Page scanning and unavailable-article retries have separate durable state. A
failed detail does not pin pagination or hide later healthy articles. Stable
document identities deduplicate session-link variants; failed candidates retain
bounded retries and cooldown metadata until recovered.

Authorized source submissions set `preserveExisting: true`. When the same stable
document arrives with different line formatting, title, date or source revision,
the service stores the complete incoming observation privately before accepting
the replay. The original source, translation progress and published report remain
authoritative. A storage failure prevents acknowledgement and cursor advancement.

Configure these repository variables after the Worker endpoints are deployed:

- `ENABLE_TECHNOLOGY_FRONTIERS_PUBLICATION=true`
- `ENABLE_TECHNOLOGY_FRONTIERS_HISTORICAL_BACKFILL=true`
- `GATEX_TECHNOLOGY_SOURCE_BIZ_SHA256`: SHA-256 of the approved publisher identity.
- `GATEX_TECHNOLOGY_TRANSLATION_MODEL`: optional text model, default `deepseek-v4-pro`.

The workflow uses the dedicated `GATEX_TECHNOLOGY_PUBLICATION_SECRET` and the
`DEEPSEEK_API_KEY` repository secrets. The Worker keeps only the SHA-256 hash of
the dedicated publication credential. Generic intake retains its existing secret
and configuration. The local Python adapter supports the old intake credential
as a fallback for compatibility. It does not require storage-admin credentials.
Its service path is `/api/integrations/technology-frontiers` on the GateX site.

The queue keeps ordered source lines, translated-block progress and source-bound
stock/native-cover receipts privately. Every source line must appear once, in order, in
the English edition. A second bilingual editorial pass checks terminology and
qualifier scope against the unchanged source-line map before marking the private
translation as reviewed. The editor returns complete corrected text keyed by
stable block IDs; code retains each block's type and source-line range. Missing,
duplicate or reordered IDs are rejected. After three invalid responses, the
same review is retried in smaller groups of original blocks; an invalid
single-block response still prevents publication. The renderer retains recognized
comparison tables as native table cells. A truncated response, missing coverage, untranslated text,
invalid cover or unreadable PDF prevents publication. Existing valid local artwork is reused without new image calls. New covers use the reviewed public GateX stock catalogue and same-origin assets; unmatched topics use native title typography. Image selection makes no AI image calls. Author, licence, source links and crop information are retained in the PDF and publication receipt. Completed reports are published only after the PDF
and cover are stored and verified; replay preserves the first publication time.

## Model response recovery

Translation, fidelity review, title creation and title review all use the same
validated response helper. Invalid model-content JSON, malformed choices or block fields,
missing text and invalid headings receive up to three attempts with validation
feedback. Models return complete text keyed by fixed source-entry IDs; code owns
all source ranges. If a body translation or fidelity review leaves Chinese text,
the next attempt receives the rejected draft alongside the original source.
If the revised draft still has embedded Chinese terms, the last attempt can ask
for an English replacement for each occurrence with its surrounding text.
The publisher substitutes those spans and validates the entire draft before
saving. Missing, duplicate or reordered IDs are rejected. Body
translation and review reduce invalid chunks down to one original entry or block.
A single source entry uses a text-only response immediately, and code binds that
complete text to its preserved source range. Flat API text may use paragraph
boundaries from rich HTML only when every non-whitespace source character matches;
the original text supplies all wording. Empty text, untranslated Chinese,
invalid block types and nonempty text replaced with a divider remain rejected.
Invalid single-item text or review output remains pending.

Keep document identity, ordering, source ranges and publication state in code;
ask the model only for the content it needs to edit. Validate before saving
progress or calling a later paid stage. Never repair malformed output by
dropping source content, accepting a summary or marking an incomplete review
as complete. Service and credential failures are not model-structure errors and
must not be retried by this content-repair helper. An edition-specific failure
still allows later queue items to run. If the production translation provider
returns HTTP 401 or 402, the publisher defers remaining editions that need that
account and can finish editions with a saved, reviewed translation. The run
reports the HTTP status and deferred count. A later run resumes from saved progress.
Idempotent GateX service requests retry transient transport and HTTP failures at
most three times. Paid model calls use a separate request path.

Use these rules for future model-driven publishing changes and add regressions
for each new failure class. The GitHub workflow's checked-out publisher is the
production implementation; older local copies are not release sources.

The historical backfill additionally requires the existing sealed runtime
identity and a `TIKHUB_WECHAT_TOKEN` repository secret authorized for the
verified source-a profile, article-list, and H5 article-detail endpoints. The
primary archive uses this same approved API profile to check the latest page
on every scheduled run while preserving its archive checkpoint and images.
Historical pagination remains independent. Missing API credentials fail the
primary collector and non-seed backfill explicitly; previously queued editions
can still be published with their separate publication credential.

The PDF uses native typography, the full translated body, one editorial/source
note inside the body and a detailed standalone final disclaimer page. Stock cover backgrounds remain text-free so the website can render accessible, responsive native titles. Native fallback covers are rendered from the original PDF title page and marked `full-page`. The public catalogue is `https://gatex.fund/images/stock/catalog.json`; no image supplier key is required.
A disclaimer states the scope of the publication and does not override mandatory
law or imply that every possible liability is excluded.

The daily run processes at most five pending editions by default. Historical
backfill prepares up to twenty source records per day by default and is
resumable until the sealed article-list cursor reaches the end. A valid empty
queue reports zero; it does not generate filler or repeatedly reissue old articles.
Failed and deferred editions remain pending. An unresolved failure makes the
Action exit with an error even if other eligible editions completed. The website's
consent-based daily digest handles subscriber mail delivery for new publications.

Run offline verification:

```sh
python3 scripts/test_technology_frontiers_daily.py
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m snapshot_pipeline.cli guard --root .
```

The APIMart `/v1/chat/completions` route defaults to streaming, so the adapter
explicitly requests `stream: false` for its validated JSON responses. See the
[provider reference](https://docs.apimart.ai/en/api-reference/texts/general/chat-completions).
