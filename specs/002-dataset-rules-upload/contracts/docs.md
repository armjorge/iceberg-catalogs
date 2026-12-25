# Docs and Tags Contract

Each database and table has a Markdown description and a data
dictionary. Short plain text goes to Glue. Full text is queryable from
`catalog_docs`.

Schema-on-read descriptions record table ranges, header rows, data
rows, skipped rows or columns, and column blocks. Those ranges are
also kept in `sheet_info`.

Every database has at least one tag. A table uses its database tags
plus its own. Tag match ignores case and outer spaces. Filtering
supports all or any, across initiatives. Tags do not grant or remove
access.

Renaming or deleting a tag updates every table that uses it after
showing how many there are.
