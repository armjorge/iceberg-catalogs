# Web Contract

The page runs locally. The online version comes later.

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
Descriptions and tags, table, Connect a warehouse.

- Initiatives come from `rules/initiatives.yml`. The left list shows
  the name. Each initiative except All initiatives has a Rename
  button. Rename changes only the name, keeps the S3 folder, and
  refreshes the list, the catalog, and the New dataset choices while
  keeping that initiative selected. After a rename, catalog titles
  show the new name without reloading the page. An empty name, a name
  already in use, or a name that breaks the current naming rules is
  rejected next to the field. Save to GitHub includes the rename.
- The catalog shows one section per initiative, with the initiative
  name as the main title and one card per database labeled
  "Database: <name>". All initiatives shows every initiative that has
  visible tables. One selected initiative shows only that one. Search
  and tags keep working. The table page labels Initiative, Database,
  and Table. A schema-on-read table saved under its own name shows
  its real row count and latest file date. The old sheet_rows case
  still works.
- New dataset starts empty and validates names next to each field
- Upload always shows the initiative, database, and table that receive
  the files
- Files are checked automatically after they are added
- After a load, files with status loaded or already_loaded leave the
  list. Failed files stay, with their date, URL, notes, and reason.
  The Upload result stays visible until new files are added or the
  dataset changes
- Each file row has Remove, and the list has Clear all. Both are
  disabled while a load is running. After a removal, the remaining
  files are checked again
- Changing the dataset while files are in the list asks
  "Keep these N files for <new dataset>?" with Keep files and Clear
  list. The Catalog Upload button does the same. The old Upload result
  is cleared when the dataset changes
- Choosing the same file again after removing it works, because the
  file input is reset after each selection
- While a load is running, the drop area and file picker are blocked
  and show "Wait for the load to finish"
- The load button says "Load 1 file" or "Load N files". The
  confirmation lists the file names and the target dataset
- File dates use a date and time picker and are stored as
  `YYYY-MM-DD HH:MM:SS`
- Preview and check write nothing
- The server copies each checked or loaded file into a temporary
  catalog-app-upload-* folder and deletes that folder when the request
  ends, including on errors. When the app starts, leftover
  catalog-app-upload-* folders older than one day are deleted. The
  user's original files are never touched
- Load happens one file at a time, after a confirm
- A file uploaded to one initiative never appears in another. Loads
  after a rename still write to the original folder.
- One bad file does not stop the others
- A file never loads in part
- Leftover cells are left out only after the person asks
- A loaded file date can be corrected without uploading again
- The API calls `src/catalog/load/`. It does not copy load logic
- Rules stay in `rules/<database>/<table>.yml`
- Descriptions stay in `descriptions/<database>/`
- Save to GitHub shows initiatives, rules, descriptions, and tags, then
  opens a pull request from a new branch based on `origin/main`, using
  a temporary worktree
- Publish descriptions writes the short text to Glue and the full text
  to `catalog_docs`, after a confirm
- Connect a warehouse shares chosen databases with MotherDuck
- Copy setup puts SQL on the clipboard and never shows or saves the key
- Every table page has Copy query
- The app never deletes tables, files, or originals
- The page never shows a button for something that is not built
- Every button shows working, done, or error next to the button

## Online page, later

The online page is a later step: private S3 + CloudFront, HTTP API,
Lambda, Cognito, and one Secrets Manager secret for the GitHub App
writer. Large online uploads go to S3 in parts. Inbox load, Fivetran,
and script upload addresses stay later.
