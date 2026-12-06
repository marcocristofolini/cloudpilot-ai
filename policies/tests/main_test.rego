package main

tags := {"team": "t", "application": "a", "environment": "dev", "cost_center": "c"}

rc(type, actions, after) := {
	"address": sprintf("%s.x", [type]),
	"type": type,
	"change": {"actions": actions, "before": null, "after": after},
}

plan(rcs) := {"resource_changes": rcs}

codes(rs) := {r.code | some r in rs}

# --- S3 ---
test_s3_public_block_disabled_denied if {
	p := plan([rc("aws_s3_bucket_public_access_block", ["create"], {"block_public_acls": false, "block_public_policy": true, "ignore_public_acls": true, "restrict_public_buckets": true})])
	"CP-S3-001" in codes(deny) with input as p
}

test_s3_public_acl_denied if {
	p := plan([rc("aws_s3_bucket", ["create"], {"acl": "public-read", "tags": tags})])
	"CP-S3-001" in codes(deny) with input as p
}

test_s3_private_secure_bucket_allowed if {
	p := plan([
		rc("aws_s3_bucket", ["create"], {"tags": tags}),
		rc("aws_s3_bucket_public_access_block", ["create"], {"block_public_acls": true, "block_public_policy": true, "ignore_public_acls": true, "restrict_public_buckets": true}),
		rc("aws_s3_bucket_server_side_encryption_configuration", ["create"], {}),
	])
	count(deny) == 0 with input as p
}

test_s3_missing_pab_and_sse_denied if {
	p := plan([rc("aws_s3_bucket", ["create"], {"tags": tags})])
	c := codes(deny) with input as p
	{"CP-S3-002", "CP-ENC-001"} <= c
}

# --- encryption ---
test_sqs_unencrypted_denied if {
	p := plan([rc("aws_sqs_queue", ["create"], {"tags": tags})])
	"CP-ENC-002" in codes(deny) with input as p
}

test_sqs_sse_allowed if {
	p := plan([rc("aws_sqs_queue", ["create"], {"sqs_managed_sse_enabled": true, "tags": tags})])
	count(deny) == 0 with input as p
}

test_sqs_kms_allowed if {
	p := plan([rc("aws_sqs_queue", ["create"], {"kms_master_key_id": "alias/x", "tags": tags})])
	count(deny) == 0 with input as p
}

test_rds_unencrypted_denied if {
	p := plan([rc("aws_db_instance", ["create"], {"storage_encrypted": false, "tags": tags})])
	"CP-ENC-003" in codes(deny) with input as p
}

# --- IAM ---
iam_policy(doc) := rc("aws_iam_policy", ["create"], {"policy": json.marshal(doc)})

test_iam_action_star_denied if {
	p := plan([iam_policy({"Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]})])
	"CP-IAM-001" in codes(deny) with input as p
}

test_iam_service_wildcard_needs_review if {
	p := plan([iam_policy({"Statement": [{"Effect": "Allow", "Action": ["s3:*"], "Resource": "arn:aws:s3:::b/*"}]})])
	count(deny) == 0 with input as p
	"CP-IAM-002" in codes(warn) with input as p
}

test_iam_resource_star_needs_review if {
	p := plan([iam_policy({"Statement": {"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": "*"}})])
	"CP-IAM-002" in codes(warn) with input as p
}

test_iam_scoped_policy_clean if {
	p := plan([iam_policy({"Statement": [{"Effect": "Allow", "Action": ["sqs:SendMessage"], "Resource": "arn:aws:sqs:us-east-1:1:q"}]})])
	count(deny) == 0 with input as p
	count(warn) == 0 with input as p
}

test_iam_deny_statement_ignored if {
	p := plan([iam_policy({"Statement": [{"Effect": "Deny", "Action": "*", "Resource": "*"}]})])
	count(deny) == 0 with input as p
}

# --- network ---
test_sg_open_ssh_denied if {
	p := plan([rc("aws_security_group", ["create"], {"tags": tags, "ingress": [{"from_port": 22, "to_port": 22, "cidr_blocks": ["0.0.0.0/0"]}]})])
	"CP-NET-001" in codes(deny) with input as p
}

test_sg_open_https_allowed if {
	p := plan([rc("aws_security_group", ["create"], {"tags": tags, "ingress": [{"from_port": 443, "to_port": 443, "cidr_blocks": ["0.0.0.0/0"], "ipv6_cidr_blocks": null}]})])
	count(deny) == 0 with input as p
}

test_sg_internal_cidr_allowed if {
	p := plan([rc("aws_security_group", ["create"], {"tags": tags, "ingress": [{"from_port": 22, "to_port": 22, "cidr_blocks": ["10.0.0.0/8"]}]})])
	count(deny) == 0 with input as p
}

test_sg_rule_all_traffic_denied if {
	p := plan([rc("aws_vpc_security_group_ingress_rule", ["create"], {"cidr_ipv4": "0.0.0.0/0", "ip_protocol": "-1"})])
	"CP-NET-001" in codes(deny) with input as p
}

# --- tags and regions ---
test_missing_tags_denied if {
	p := plan([rc("aws_sqs_queue", ["create"], {"sqs_managed_sse_enabled": true, "tags": {"team": "t"}})])
	r := [x | some x in deny; x.code == "CP-TAG-001"] with input as p
	count(r) == 1
	r[0].evidence.missing == ["application", "cost_center", "environment"]
}

test_region_not_allowed_denied if {
	p := {"resource_changes": [], "configuration": {"provider_config": {"aws": {"expressions": {"region": {"constant_value": "eu-west-1"}}}}}}
	"CP-REG-001" in codes(deny) with input as p
}

test_region_allowed if {
	p := {"resource_changes": [], "configuration": {"provider_config": {"aws": {"expressions": {"region": {"constant_value": "us-east-1"}}}}}}
	count(deny) == 0 with input as p
}

# --- approvals ---
test_critical_delete_needs_approval if {
	p := plan([rc("aws_db_instance", ["delete"], {})])
	"CP-DEL-001" in codes(warn) with input as p
}

test_replace_critical_needs_approval if {
	p := plan([rc("aws_dynamodb_table", ["delete", "create"], {"tags": tags})])
	"CP-DEL-001" in codes(warn) with input as p
}

test_noncritical_delete_flagged_destructive if {
	p := plan([rc("aws_sqs_queue", ["delete"], {})])
	c := codes(warn) with input as p
	c == {"CP-DESTR-001"}
}

test_prod_db_update_needs_approval if {
	p := plan([rc("aws_db_instance", ["update"], {"storage_encrypted": true, "tags": object.union(tags, {"environment": "prod"})})])
	"CP-DB-001" in codes(warn) with input as p
}

test_dev_db_update_no_approval if {
	p := plan([rc("aws_db_instance", ["update"], {"storage_encrypted": true, "tags": tags})])
	count(warn) == 0 with input as p
}

test_low_risk_create_is_automatic if {
	p := plan([rc("aws_sqs_queue", ["create"], {"sqs_managed_sse_enabled": true, "tags": tags})])
	count(deny) == 0 with input as p
	count(warn) == 0 with input as p
}

# --- cost ---
cost_ctx(c) := {"resource_changes": [], "cloudpilot_context": {"cost": c}}

base_cost := {"complete": true, "monthly_increase_usd": 10, "request_limit_usd": 500, "approval_threshold_usd": 100, "budget_remaining_usd": 1000}

test_cost_within_limits_clean if {
	p := cost_ctx(base_cost)
	count(deny) == 0 with input as p
	count(warn) == 0 with input as p
}

test_cost_above_threshold_needs_approval if {
	p := cost_ctx(object.union(base_cost, {"monthly_increase_usd": 180}))
	"CP-COST-001" in codes(warn) with input as p
	count(deny) == 0 with input as p
}

test_cost_above_request_limit_denied if {
	p := cost_ctx(object.union(base_cost, {"monthly_increase_usd": 900, "budget_remaining_usd": 5000}))
	"CP-COST-002" in codes(deny) with input as p
}

test_cost_above_budget_denied if {
	p := cost_ctx(object.union(base_cost, {"monthly_increase_usd": 50, "budget_remaining_usd": 20}))
	"CP-COST-003" in codes(deny) with input as p
}

test_incomplete_cost_needs_review if {
	p := cost_ctx(object.union(base_cost, {"complete": false, "unpriced": ["aws_foo"]}))
	"CP-COST-004" in codes(warn) with input as p
}

test_no_context_no_cost_findings if {
	count(deny) == 0 with input as plan([])
	count(warn) == 0 with input as plan([])
}
