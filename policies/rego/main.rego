# CloudPilot deterministic policies. Input: `terraform show -json` plan, optionally with a
# top-level `cloudpilot_context` object (cost limits). Conftest reads `deny` (blocking) and `warn`
# (human approval required); the backend reads the same two sets through `opa eval`.
package main

required_tags := {"team", "application", "environment", "cost_center"}

allowed_regions := {"us-east-1", "us-west-2", "sa-east-1"}

critical_types := {
	"aws_db_instance", "aws_rds_cluster", "aws_dynamodb_table", "aws_kms_key", "aws_iam_role",
}

taggable_types := {
	"aws_s3_bucket", "aws_sqs_queue", "aws_db_instance", "aws_security_group", "aws_instance",
	"aws_cloudwatch_metric_alarm", "aws_iam_role", "aws_kms_key", "aws_rds_cluster",
}

# ---------- helpers ----------

finding(code, resource, severity, msg, evidence, action) := {
	"code": code,
	"resource": resource,
	"severity": severity,
	"msg": msg,
	"evidence": evidence,
	"action": action,
}

active(rc) if {
	some a in rc.change.actions
	a in {"create", "update"}
}

after(rc) := a if {
	a := rc.change.after
	is_object(a)
} else := {}

before(rc) := b if {
	b := rc.change.before
	is_object(b)
} else := {}

mod(rc) := object.get(rc, "module_address", "")

has_sibling(rc, type) if {
	some o in input.resource_changes
	o.type == type
	active(o)
	mod(o) == mod(rc)
}

nz(o, k) := v if {
	v := o[k]
	is_array(v)
} else := []

as_array(x) := x if is_array(x)

as_array(x) := [x] if not is_array(x)

env_of(rc) := e if {
	e := after(rc).tags.environment
} else := e if {
	e := before(rc).tags.environment
} else := ""

open_cidr(c) if c in {"0.0.0.0/0", "::/0"}

web_port(from_port, to_port) if {
	from_port == to_port
	from_port in {80, 443}
}

# ---------- S3 ----------

pab_keys := ["block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets"]

deny contains finding(
	"CP-S3-001", rc.address, "critical",
	sprintf("S3 public access block is disabled on %s (%s)", [rc.address, concat(", ", disabled)]),
	{"disabled": disabled},
	"Set block_public_acls, block_public_policy, ignore_public_acls and restrict_public_buckets to true.",
) if {
	some rc in input.resource_changes
	rc.type == "aws_s3_bucket_public_access_block"
	active(rc)
	disabled := [k | some k in pab_keys; object.get(after(rc), k, false) != true]
	count(disabled) > 0
}

deny contains finding(
	"CP-S3-001", rc.address, "critical",
	sprintf("%s grants a public ACL", [rc.address]),
	{"acl": after(rc).acl},
	"Use a private ACL (or BucketOwnerEnforced) and share data through IAM.",
) if {
	some rc in input.resource_changes
	rc.type in {"aws_s3_bucket", "aws_s3_bucket_acl"}
	active(rc)
	after(rc).acl in {"public-read", "public-read-write", "authenticated-read"}
}

deny contains finding(
	"CP-S3-002", rc.address, "high",
	sprintf("%s has no public access block in its module", [rc.address]),
	{"module": mod(rc)},
	"Add aws_s3_bucket_public_access_block with all four settings enabled.",
) if {
	some rc in input.resource_changes
	rc.type == "aws_s3_bucket"
	active(rc)
	not has_sibling(rc, "aws_s3_bucket_public_access_block")
}

# ---------- encryption ----------

deny contains finding(
	"CP-ENC-001", rc.address, "high",
	sprintf("%s has no server-side encryption configuration", [rc.address]),
	{"module": mod(rc)},
	"Add aws_s3_bucket_server_side_encryption_configuration (AES256 or aws:kms).",
) if {
	some rc in input.resource_changes
	rc.type == "aws_s3_bucket"
	active(rc)
	not has_sibling(rc, "aws_s3_bucket_server_side_encryption_configuration")
}

sqs_encrypted(rc) if after(rc).sqs_managed_sse_enabled == true

sqs_encrypted(rc) if {
	k := after(rc).kms_master_key_id
	k != null
	k != ""
}

sqs_encrypted(rc) if rc.change.after_unknown.kms_master_key_id == true

deny contains finding(
	"CP-ENC-002", rc.address, "high",
	sprintf("SQS queue %s is not encrypted at rest", [rc.address]),
	{"sqs_managed_sse_enabled": object.get(after(rc), "sqs_managed_sse_enabled", null)},
	"Set sqs_managed_sse_enabled = true or provide kms_master_key_id.",
) if {
	some rc in input.resource_changes
	rc.type == "aws_sqs_queue"
	active(rc)
	not sqs_encrypted(rc)
}

deny contains finding(
	"CP-ENC-003", rc.address, "high",
	sprintf("RDS instance %s is not encrypted at rest", [rc.address]),
	{"storage_encrypted": object.get(after(rc), "storage_encrypted", null)},
	"Set storage_encrypted = true.",
) if {
	some rc in input.resource_changes
	rc.type == "aws_db_instance"
	active(rc)
	object.get(after(rc), "storage_encrypted", false) != true
}

# ---------- IAM ----------

policy_statements(rc) := [s |
	rc.type in {"aws_iam_policy", "aws_iam_role_policy", "aws_iam_user_policy", "aws_iam_group_policy"}
	is_string(after(rc).policy)
	doc := json.unmarshal(after(rc).policy)
	s := as_array(doc.Statement)[_]
	s.Effect == "Allow"
]

deny contains finding(
	"CP-IAM-001", rc.address, "critical",
	sprintf("IAM policy %s allows every action (Action \"*\")", [rc.address]),
	{"statement": s},
	"List the specific actions the workload needs.",
) if {
	some rc in input.resource_changes
	active(rc)
	some s in policy_statements(rc)
	some a in as_array(s.Action)
	a in {"*", "*:*"}
}

warn contains finding(
	"CP-IAM-002", rc.address, "high",
	sprintf("IAM policy %s uses a wildcard (service-wide action or Resource \"*\"): human review required", [rc.address]),
	{"statement": s},
	"Scope actions and resources, or obtain a security review.",
) if {
	some rc in input.resource_changes
	active(rc)
	some s in policy_statements(rc)
	not wildcard_all_actions(s)
	wildcard_scope(s)
}

wildcard_all_actions(s) if {
	some a in as_array(s.Action)
	a in {"*", "*:*"}
}

wildcard_scope(s) if {
	some a in as_array(s.Action)
	endswith(a, ":*")
}

wildcard_scope(s) if {
	some r in as_array(s.Resource)
	r == "*"
}

# ---------- network ----------

deny contains finding(
	"CP-NET-001", rc.address, "critical",
	sprintf("Security group %s exposes port %v-%v to the internet", [rc.address, rule.from_port, rule.to_port]),
	{"from_port": rule.from_port, "to_port": rule.to_port, "cidr": cidr},
	"Restrict the source CIDR; only ports 80/443 may be open to 0.0.0.0/0.",
) if {
	some rc in input.resource_changes
	rc.type == "aws_security_group"
	active(rc)
	some rule in nz(after(rc), "ingress")
	some cidr in array.concat(nz(rule, "cidr_blocks"), nz(rule, "ipv6_cidr_blocks"))
	open_cidr(cidr)
	not web_port(rule.from_port, rule.to_port)
}

deny contains finding(
	"CP-NET-001", rc.address, "critical",
	sprintf("Ingress rule %s exposes port %v-%v to the internet", [rc.address, object.get(after(rc), "from_port", "all"), object.get(after(rc), "to_port", "all")]),
	{"cidr": cidr, "ip_protocol": object.get(after(rc), "ip_protocol", null)},
	"Restrict the source CIDR; only ports 80/443 may be open to 0.0.0.0/0.",
) if {
	some rc in input.resource_changes
	rc.type == "aws_vpc_security_group_ingress_rule"
	active(rc)
	some cidr in [object.get(after(rc), "cidr_ipv4", ""), object.get(after(rc), "cidr_ipv6", "")]
	open_cidr(cidr)
	not web_port(object.get(after(rc), "from_port", -1), object.get(after(rc), "to_port", -2))
}

# ---------- tags and regions ----------

has_tag(rc, t) if {
	v := after(rc).tags[t]
	v != ""
}

deny contains finding(
	"CP-TAG-001", rc.address, "medium",
	sprintf("%s is missing mandatory tags: %s", [rc.address, concat(", ", missing)]),
	{"missing": missing},
	"Add the missing tags (team, application, environment, cost_center).",
) if {
	some rc in input.resource_changes
	rc.type in taggable_types
	active(rc)
	missing := sort([t | some t in required_tags; not has_tag(rc, t)])
	count(missing) > 0
}

deny contains finding(
	"CP-REG-001", sprintf("provider.%s", [name]), "high",
	sprintf("Region %s is not approved", [region]),
	{"region": region, "allowed": sort(allowed_regions)},
	"Use one of the approved regions.",
) if {
	some name, cfg in input.configuration.provider_config
	region := cfg.expressions.region.constant_value
	not region in allowed_regions
}

# ---------- approvals: destructive / critical / production ----------

warn contains finding(
	"CP-DEL-001", rc.address, "critical",
	sprintf("%s is a critical resource and would be deleted or replaced: human approval required", [rc.address]),
	{"actions": rc.change.actions},
	"Confirm backups and blast radius, then obtain human approval.",
) if {
	some rc in input.resource_changes
	"delete" in rc.change.actions
	rc.type in critical_types
}

warn contains finding(
	"CP-DESTR-001", rc.address, "medium",
	sprintf("%s would be deleted or replaced (destructive change): review required", [rc.address]),
	{"actions": rc.change.actions},
	"Confirm the resource is no longer needed.",
) if {
	some rc in input.resource_changes
	"delete" in rc.change.actions
	not rc.type in critical_types
}

warn contains finding(
	"CP-DB-001", rc.address, "high",
	sprintf("Production database %s is changing: human approval required", [rc.address]),
	{"actions": rc.change.actions, "environment": "prod"},
	"Obtain approval from the data owner before applying.",
) if {
	some rc in input.resource_changes
	rc.type in {"aws_db_instance", "aws_rds_cluster"}
	env_of(rc) == "prod"
	rc.change.actions != ["no-op"]
	rc.change.actions != ["read"]
}

# ---------- cost (values come from the FinOps engine through cloudpilot_context) ----------

cost := input.cloudpilot_context.cost

deny contains finding(
	"CP-COST-002", "request", "high",
	sprintf("Estimated monthly increase US$ %.2f exceeds the per-request limit US$ %.2f", [cost.monthly_increase_usd, cost.request_limit_usd]),
	{"monthly_increase_usd": cost.monthly_increase_usd, "request_limit_usd": cost.request_limit_usd},
	"Reduce the scope or ask the platform team to raise the limit.",
) if {
	cost.complete == true
	cost.monthly_increase_usd > cost.request_limit_usd
}

deny contains finding(
	"CP-COST-003", "request", "high",
	sprintf("Estimated increase US$ %.2f exceeds the remaining team budget US$ %.2f", [cost.monthly_increase_usd, cost.budget_remaining_usd]),
	{"monthly_increase_usd": cost.monthly_increase_usd, "budget_remaining_usd": cost.budget_remaining_usd},
	"Free budget or request a budget increase.",
) if {
	cost.complete == true
	cost.monthly_increase_usd > cost.budget_remaining_usd
}

warn contains finding(
	"CP-COST-001", "request", "medium",
	sprintf("Estimated monthly increase US$ %.2f is above the approval threshold US$ %.2f", [cost.monthly_increase_usd, cost.approval_threshold_usd]),
	{"monthly_increase_usd": cost.monthly_increase_usd, "approval_threshold_usd": cost.approval_threshold_usd},
	"Additional approval required for a relevant cost increase.",
) if {
	cost.complete == true
	cost.monthly_increase_usd > cost.approval_threshold_usd
	cost.monthly_increase_usd <= cost.request_limit_usd
}

warn contains finding(
	"CP-COST-004", "request", "medium",
	"Cost estimate is incomplete (some resources have no price data): human review required",
	{"unpriced": object.get(cost, "unpriced", [])},
	"Provide pricing (for example with Infracost) or review the cost manually.",
) if cost.complete == false
