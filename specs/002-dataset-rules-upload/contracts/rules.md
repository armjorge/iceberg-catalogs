# Rule Contract

One YAML file per table. Rules are read from a local folder. Each rule
is at `rules/<database>/<table>.yml`.

Initiatives are at `rules/initiatives.yml`, with a name, databases,
and an optional folder. The name is what people see. The folder is
what S3 paths use. If folder is missing, it equals the name. Rename
changes only the name. If folder is missing, the old name is saved as
folder first. Rename never moves, copies, or deletes S3 or Glue
objects. Every save of the initiative list keeps the folder.

Required: `dataset`, `schema`.

Schema on write also needs `versions` before upload. A dataset with no
columns shows "Needs columns" and does not accept uploads. Each
version names accepted sheets, the header row, and columns. A column
may list several header names. Optional columns may be missing. A
column may be marked `date` so Excel serial numbers become
`YYYY-MM-DD`. Headers left out are listed in `ignored_headers`.
Conditions are "when column X is A, write B", per row or for the whole
file.

`ignore_case_and_trim` defaults to true.

A later version may add or remove a column. Removal affects new files
only.

Schema on read may keep optional table positions. Those notes do not
change what gets loaded.

If the rules folder or the rule file is missing, the command names the
expected path.

When a file matches no version, the reason lists the unknown headers
and the missing required columns.

A page draft does not stop on a `%` header or two headers with the
same name. Those columns are marked "Needs a name".

Public example: `retail_logistics.orders`, synthetic, more than one
layout, stored at
`examples/retail_logistics/rules/retail_logistics/orders.yml`.
