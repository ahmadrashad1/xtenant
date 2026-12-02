# windmill RLS census

Every `backend/migrations/*.up.sql` in `windmill-labs/windmill` read as text.

| metric | value |
| --- | --- |
| enable rls | 41 |
| disable rls | 3 |
| force rls | 0 |
| no force rls | 0 |
| create policy | 359 |
| drop policy | 84 |
| alter policy | 0 |
| bypassrls | 1 |
| security invoker | 0 |
| security definer | 3 |
| grant role | 77 |
| policies parsed | 318 |
| policies constraining workspace | 12 |
| policies using true | 33 |
| migrations total | 737 |
| migrations touching rls | 58 |
| fetch errors | 0 |

## Migrations touching RLS

| migration | enable | disable | force | create policy | drop policy |
| --- | --- | --- | --- | --- | --- |
| 20220123221903_first | 5 | 0 | 0 | 15 | 1 |
| 20220707094935_add_client_to_account | 1 | 0 | 0 | 2 | 0 |
| 20220802211304_capture | 1 | 0 | 0 | 2 | 0 |
| 20220903220634_audit_username | 0 | 0 | 0 | 2 | 2 |
| 20221024225533_apps | 0 | 0 | 0 | 2 | 0 |
| 20221203080006_apps_2 | 1 | 0 | 0 | 0 | 0 |
| 20221215101605_share_job_to_owner | 0 | 0 | 0 | 4 | 0 |
| 20221219051235_folders_2 | 1 | 0 | 0 | 3 | 0 |
| 20230131143413_more_folders_privilege | 0 | 0 | 0 | 2 | 0 |
| 20230131145602_more_folders_privilege_2 | 0 | 0 | 0 | 1 | 0 |
| 20230327201258_add_granular_share_apps | 0 | 0 | 0 | 2 | 0 |
| 20230507170410_raw_app | 0 | 0 | 0 | 5 | 0 |
| 20230515131104_rls_raw_app | 1 | 0 | 0 | 0 | 0 |
| 20230527141935_remove_starter_policies | 0 | 0 | 0 | 0 | 1 |
| 20240113112935_remove_account_perms | 0 | 1 | 0 | 0 | 3 |
| 20240207211936_accept_missing_config_in_policies_2 | 0 | 0 | 0 | 10 | 10 |
| 20240213205957_audit_log_setting | 0 | 0 | 0 | 1 | 1 |
| 20240216100535_improve_policies | 0 | 0 | 0 | 23 | 23 |
| 20240331125020_webhooks_audits | 0 | 0 | 0 | 1 | 0 |
| 20240415144144_tighten_delete_permissions | 0 | 0 | 0 | 35 | 33 |
| 20240416175148_tighten_delete_perms2 | 0 | 0 | 0 | 1 | 1 |
| 20240531202816_add_schedule_audit_log_rule | 0 | 0 | 0 | 1 | 0 |
| 20240917172503_job_routing | 1 | 0 | 0 | 6 | 0 |
| 20241002163207_add_websocket_triggers | 1 | 0 | 0 | 15 | 0 |
| 20241006144414_admin_policy | 0 | 0 | 0 | 1 | 0 |
| 20241112104946_kafka_triggers | 1 | 0 | 0 | 15 | 0 |
| 20241123152203_postgres_triggers | 1 | 0 | 0 | 15 | 0 |
| 20250102145420_more_captures | 1 | 0 | 0 | 2 | 3 |
| 20250106164709_nats_triggers | 1 | 0 | 0 | 15 | 0 |
| 20250116084044_fix_capture_policy | 0 | 0 | 0 | 13 | 0 |
| 20250130184358_sqs_trigger | 1 | 0 | 0 | 15 | 0 |
| 20250201124344_v2_job_runtime | 0 | 0 | 0 | 1 | 0 |
| 20250201124345_v2_job_status | 0 | 0 | 0 | 1 | 0 |
| 20250201124431_v2_job | 0 | 0 | 0 | 6 | 0 |
| 20250205131518_see_own_fix_job | 0 | 0 | 0 | 1 | 1 |
| 20250205131519_windmill_admin_skip_bypassrls_on_v2_job | 0 | 0 | 0 | 1 | 1 |
| 20250207172929_mqtt_trigger | 1 | 0 | 0 | 15 | 0 |
| 20250323135044_add-gcp-trigger-table | 1 | 0 | 0 | 15 | 0 |
| 20250905153025_add_email_triggers | 1 | 0 | 0 | 15 | 0 |
| 20250925105841_flow_conversations | 2 | 0 | 0 | 4 | 0 |
| 20251030104400_folder_group_permission_history | 2 | 0 | 0 | 8 | 0 |
| 20260125000000_v2_finalize | 0 | 2 | 0 | 0 | 0 |
| 20260206000000_consolidate_live_index_migrations | 1 | 0 | 0 | 0 | 0 |
| 20260207000001_concurrent_indexes_v2_job | 1 | 0 | 0 | 0 | 0 |
| 20260311100000_audit_partitioning | 1 | 0 | 0 | 5 | 0 |
| 20260413160755_add_http_trigger_insert_delete_policies | 0 | 0 | 0 | 8 | 0 |
| 20260420162905_add_azure_trigger | 1 | 0 | 0 | 15 | 0 |
| 20260714230440_wrap_session_gucs_in_rls_policies | 0 | 0 | 0 | 1 | 1 |
| 20260721082249_add_amqp_trigger | 1 | 0 | 0 | 15 | 0 |
| 20260807103416_resource_version | 1 | 0 | 0 | 2 | 0 |
| 20260812100659_ai_evals | 5 | 0 | 0 | 26 | 0 |
| 20260813164338_ai_token_usage | 1 | 0 | 0 | 1 | 0 |
| 20260814090221_trigger_history | 1 | 0 | 0 | 5 | 0 |
| 20260914135805_ai_shared_artifact | 1 | 0 | 0 | 1 | 0 |
| 20261015155831_ai_shared_session | 1 | 0 | 0 | 1 | 0 |
| 20261022000335_audit_insert_policy_windmill_user | 0 | 0 | 0 | 1 | 3 |
| 20261117111023_ai_shared_session_opened | 1 | 0 | 0 | 1 | 0 |
| 20261120154015_recent_run_hidden_item | 1 | 0 | 0 | 1 | 0 |

## Policies that constrain workspace_id

- `see_starter` on `completed_job` (SELECT, roles=['-'])
- `see_extra_perms_user` on `usr_to_group` (ALL, roles=['-'])
- `see_extra_perms_groups` on `usr_to_group` (ALL, roles=['-'])
- `see_from_allowed_runnables` on `capture` (ALL, roles=['windmill_user'])
- `see_from_allowed_runnables` on `capture_config` (ALL, roles=['windmill_user'])
- `see_extra_perms_user` on `folder_permission_history` (SELECT, roles=['windmill_user'])
- `see_extra_perms_groups` on `folder_permission_history` (SELECT, roles=['windmill_user'])
- `see_extra_perms_user` on `group_permission_history` (SELECT, roles=['windmill_user'])
- `see_extra_perms_groups` on `group_permission_history` (SELECT, roles=['windmill_user'])
- `see_parent_resource` on `resource_version` (SELECT, roles=['windmill_user'])
- `see_parent_dataset` on `eval_case` (SELECT, roles=['windmill_user'])
- `see_parent_dataset` on `eval_experiment` (SELECT, roles=['windmill_user'])
