# Web Contract

Private sign-in is required.

Pages: Catalog, Upload, Schema, Descriptions, Tags.

- Upload shows the initiative that receives the files
- A file uploaded to one initiative never appears in another
- Schema shows the dataset upload address
- Rule and description edits save to the private repo with history
- Large uploads go to S3 in parts
- The API calls `src/catalog/load/`. It does not copy load logic
- Fivetran tables are marked Fivetran and have no Upload button

The page is the cheapest serverless stack: private S3 + CloudFront,
HTTP API, Lambda, Cognito, and one Secrets Manager secret for the
GitHub App writer.
