# s3 module (approved: `aws-s3-bucket` v1.0.0)

Private bucket: public access block (all four), BucketOwnerEnforced, SSE (AES256 or AWS-managed
KMS), versioning on by default, TLS-only bucket policy, lifecycle housekeeping (multipart abort,
optional expiration, noncurrent-version expiration). Tags `team`, `application`, `environment`,
`cost_center` are mandatory. Not exposed on purpose: ACLs, public policies, force_destroy.
