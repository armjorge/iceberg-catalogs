# Rule Contract

One YAML file per table. Rules are read from a local folder. Each rule
is at `rules/<database>/<table>.yml`.

Required: `dataset`, `schema`.

Schema on write also needs `versions`. Each version names accepted
sheets, the header row, and columns. A column may list several header
names. Optional columns may be missing. A column may be marked `date`
so Excel serial numbers become `YYYY-MM-DD`.

`ignore_case_and_trim` defaults to true.

A later version may add or remove a column. Removal affects new files
only.

If the rules folder or the rule file is missing, the command names the
expected path.

When a file matches no version, the reason lists the unknown headers
and the missing required columns.

Public example: `retail_logistics.orders`, synthetic, more than one
layout, stored at
`examples/retail_logistics/rules/retail_logistics/orders.yml`.
