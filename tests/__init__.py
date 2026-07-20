"""Session Server 测试

测试内容：
- Session 管理 (CRUD + 幂等锁)
- 配置加载
- 用户白名单检查
- Runner 进程管理
- 飞书消息解析
"""

# TODO: 添加单元测试和集成测试
#
# test_session.py:
#   - test_create_session
#   - test_project_lock
#   - test_session_status_transitions
#
# test_config.py:
#   - test_load_secrets
#   - test_allowed_users
#   - test_project_whitelist
#
# test_feishu.py:
#   - test_parse_cc_command
#   - test_user_whitelist_check
#   - test_chat_type_filter
#
# test_runner.py:
#   - test_process_group_cleanup
#   - test_timeout_kill
