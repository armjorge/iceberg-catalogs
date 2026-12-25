# Web Contract

The page runs locally first. The online version comes later.

## Local page

Start with `catalog-app`. It listens on `127.0.0.1` only, opens the
browser, and uses the current `aws login` session and the saved rules
folder.

If the login has expired, the page says so and shows `aws login`.
If the rules folder is missing, the page says so and shows
`catalog upload <file> --dataset <database.table> --rules <folder> --preview`.

Requests must come from the page itself: the Host header must be
`127.0.0.1` or `localhost`, and each run has a random token. A request
without the token is refused.

Screens: Catalog, Upload, New dataset, Schema on write, Schema on read,
Descriptions and tags.

- Upload always shows the initiative and dataset that receive the files
- Preview runs before load and writes nothing
- Load happens only after a confirm
- A file uploaded to one initiative never appears in another
- One bad file does not stop the others
- A file never loads in part
- The API calls `src/catalog/load/`. It does not copy load logic
- Rules stay in `rules/<database>/<table>.yml`
- Descriptions stay in `descriptions/<database>/`
- Save to GitHub shows the changes, then opens a pull request from a
  new branch based on `origin/main`, using a temporary worktree
- Publish descriptions writes the short text to Glue and the full text
  to `catalog_docs`, after a confirm
- The app never deletes tables, files, or originals
- The page never shows a button for something that is not built

## Online page, later

The online page is a later step: private S3 + CloudFront, HTTP API,
Lambda, Cognito, and one Secrets Manager secret for the GitHub App
writer. Large online uploads go to S3 in parts.
