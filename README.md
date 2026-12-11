# paperless-ngx-qr-code-parser

A parser plugin for [Paperless-ngx](https://github.com/paperless-ngx/paperless-ngx) that
reads contact information from QR codes, e.g. on business cards, and stores it in custom
fields. It is separate from the built-in document-tracking barcode settings, and needs no
changes to Paperless-ngx.

> Third-party plugins are not supported by the Paperless-ngx maintainers. Reproduce any
> problem with the plugin removed before reporting it to them.
>
> This plugin was written with AI assistance and has not been run against a live
> Paperless-ngx yet. Try it on a test instance first.

## What it does

While enabled, the plugin takes over PDFs and images from the Tesseract parser (its score
is one higher), parses them exactly the same, and then reads the QR codes on the first
pages.

- Recognized: vCards, MECARDs, `tel:` links (phone number) and `http(s)://` links (URL).
  A bare number is never read as a phone number.
- The first value of each kind found is used.
- New documents: the values are written when the document is stored.
- Reprocessing a stored document (and `document_archiver`): its custom fields are filled
  right away. For documents with versions, the newest version is read and the root
  document is updated.
- Fields that already have a value are never changed. The custom fields must already exist.
  A phone number needs a text field, a URL a URL or text field. Otherwise the value is
  skipped and a warning is logged.
- JPG, PNG, TIFF and other images are read too, not only PDFs.

## Install with Docker Compose only

Add this to your compose file. Nothing needs to be created next to it. The plugin is
installed from GitHub each time the container starts, so the container needs internet
access.

```yaml
services:
  webserver:
    # ...your existing settings...
    environment:
      # ...your existing variables...
      PAPERLESS_BARCODE_FIELDS_ENABLED: "true"
      #PAPERLESS_BARCODE_FIELDS_MAPPING: '{"phone": "Phone number", "url": "URL"}'
    configs:
      - source: install-qr-code-parser
        target: /custom-cont-init.d/10-install-qr-code-parser.sh
        mode: 0555

configs:
  install-qr-code-parser:
    content: |
      #!/bin/bash
      set -e
      PLUGIN=https://github.com/Nawor3565/paperless-ngx-qr-code-parser/archive/refs/heads/main.zip
      if command -v uv >/dev/null 2>&1; then
        uv pip install --system --no-cache --break-system-packages "$$PLUGIN"
      else
        pip install --no-cache-dir --break-system-packages "$$PLUGIN"
      fi
```

Notes:

- `configs` with inline `content` needs Docker Compose 2.23.1 or newer. The `$$` stops
  Compose from substituting the variable. To pin a release, use
  `.../archive/refs/tags/<tag>.zip` instead of `main.zip`.
- The script runs as root before Paperless-ngx starts, using the
  [custom container initialization](https://docs.paperless-ngx.com/advanced_usage/#custom-container-initialization)
  feature of the image.
- If you can't use `configs`, run the install in the service's `entrypoint` instead:
  `entrypoint: ["/bin/bash", "-c", "uv pip install --system --break-system-packages <url> && exec /init"]`.
- Create the custom fields first (Settings, Custom Fields): `Phone number` as Text and
  `URL` as URL, or whatever names you set in the mapping.
- Recreate the container (`docker compose up -d --force-recreate webserver`) and look for
  `Loaded third-party parser` in its log.
- The plugin uses internals of Paperless-ngx (`paperless.parsers.tesseract`,
  `documents.search`, `documents.versioning`), so it needs a recent version, 3.x. On an
  older one it logs `Failed to load parser entrypoint` and does nothing.

## Settings

Environment variables of the Paperless-ngx container (or `paperless.conf`):

| Variable                             | Default                                   |                                         |
| ------------------------------------ | ----------------------------------------- | --------------------------------------- |
| `PAPERLESS_BARCODE_FIELDS_ENABLED`   | `false`                                   | Turns the feature on                    |
| `PAPERLESS_BARCODE_FIELDS_MAPPING`   | `{"phone": "Phone number", "url": "URL"}` | Custom field name for each kind         |
| `PAPERLESS_BARCODE_FIELDS_MAX_PAGES` | `3`                                       | Pages (or TIFF frames) to scan, 0 = all |
| `PAPERLESS_BARCODE_FIELDS_DPI`       | `300`                                     | Resolution PDF pages are read at        |

## Limits

- Documents that Paperless-ngx sends to a remote OCR parser are not read, as that parser
  wins over this one.
- Workflows triggered on document added run before the fields are set.
- HEIC images are left to the built-in parser.

## Development

The parts that don't need Paperless-ngx can be tested on their own:

    python -m pip install pytest
    python -m pytest
