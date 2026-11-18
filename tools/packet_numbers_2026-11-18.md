# Message numbers before and after the 2026-11-18 game update

Made by `tools/remap_packets.py` from client-server's recordings sandbox-5-20261117-163323 (before, 5 h) and
sandbox-5-20261118-124354 + -125833 (after, 0.65 h). Names: client-server's traffic/protocol.py (its numbers are the
ones before). Checked by hand on the day's bodies: set field, a player entering / leaving, the shop's sign, header
and list (tests/test_opcodes_20261118.py), the client's enter portal; the NPC messages by their NPCs.
MapleMarket reads: S 0x1a5 0x229 0x22a 0x1b4 0x578 0x579, C 0xd3 (packet_numbers.py, the set "2026-11-18").

Unknown (too rare in these recordings to place): see the `?` rows; by the runs around them, npc_action 0x456 and
the drops 0x471 / 0x472 are most likely -4 (0x452 / 0x46d / 0x46e). Weak: C 0x2b2 (-3) rests on one message.

## Runs

| dir | before | shift |
|---|---|---|
| C | 0x70..0x186 | +0 |
| C | 0x191..0x24f | -2 |
| C | 0x2b2..0x2b2 | -3 |
| C | 0x2da..0x2da | -2 |
| C | 0x41f..0x42a | -1 |
| S | 0x0..0xa9 | +0 |
| S | 0xad..0xfe | -1 |
| S | 0x10e..0x183 | -3 |
| S | 0x18c..0x26f | -4 |
| S | 0x279..0x2bb | -3 |
| S | 0x314..0x340 | -4 |
| S | 0x370..0x39d | -5 |
| S | 0x452..0x454 | -4 |
| S | 0x575..0x62e | -2 |


## Every message

| dir | before | after | how | name |
|---|---|---|---|---|
| C | 0x70 | 0x70 | matched | client_context_report |
| C | 0x71 | 0x71 | matched | login_connect_marker |
| C | 0x72 | 0x72 | matched | patcher_log_report |
| C | 0x73 | 0x73 | matched | passport_login |
| C | 0x75 | 0x75 | matched | select_world |
| C | 0x76 | 0x76 | matched | client_environment |
| C | 0x77 | 0x77 | matched | file_check_report |
| C | 0x78 | 0x78 | matched | hardware_identity |
| C | 0x79 | 0x79 | matched | select_character |
| C | 0x7a | 0x7a | run 0x79..0x7d | login_session |
| C | 0x7d | 0x7d | matched | channel_enter |
| C | 0x80 | 0x80 | matched | world_list_request |
| C | 0x96 | 0x96 | matched | login_session |
| C | 0x9b | 0x9b | matched | login_pong |
| C | 0x9c | 0x9c | matched | debug_register_report |
| C | 0xa1 | 0xa1 | matched | login_session |
| C | 0xa2 | 0xa2 | run 0xa1..0xa6 | file_list_result |
| C | 0xa3 | 0xa3 | run 0xa1..0xa6 | data_file_list_report |
| C | 0xa4 | 0xa4 | run 0xa1..0xa6 | data_file_path_report |
| C | 0xa6 | 0xa6 | matched | login_session |
| C | 0xb9 | 0xb9 | matched | device_stamp |
| C | 0xba | 0xba | matched | input_idle_flag |
| C | 0xbc | 0xbc | matched | channel_status_request |
| C | 0xbe | 0xbe | run 0xbc..0xc1 | hourly_activity_summary |
| C | 0xc1 | 0xc1 | matched | login_session |
| C | 0xc5 | 0xc5 | matched | client_state_poll_answer |
| C | 0xd3 | 0xd3 | matched | enter_portal |
| C | 0xd4 | 0xd4 | matched | change_channel |
| C | 0xdb | 0xdb | matched | move |
| C | 0xde | 0xde | matched | field_entered_1 |
| C | 0xef | 0xef | matched | set_title_item |
| C | 0x13f | 0x13f | matched | sent_packet_counter |
| C | 0x14e | 0x14e | matched | floor_portal |
| C | 0x153 | 0x153 | run 0x14e..0x155 | quest_action |
| C | 0x155 | 0x155 | matched | own_buffs_changed_ack |
| C | 0x161 | 0x161 | matched | screen_resolution |
| C | 0x177 | 0x177 | matched | client_value_check_answer |
| C | 0x181 | 0x181 | matched | mini_room_action |
| C | 0x186 | 0x186 | matched | field_entered_3 |
| C | 0x191 | 0x18f | matched |  |
| C | 0x194 | 0x192 | matched |  |
| C | 0x196 | 0x194 | matched | field_entered_4 |
| C | 0x1a7 | 0x1a5 | matched | skill_check_report |
| C | 0x1c3 | 0x1c1 | matched | own_character_report |
| C | 0x1ef | 0x1ed | matched | event_report |
| C | 0x1f3 | 0x1f1 | matched | key_sequence_fingerprint |
| C | 0x1f9 | 0x1f7 | run 0x1f3..0x229 | decoy_report |
| C | 0x1fe | 0x1fc | run 0x1f3..0x229 | character_info_request |
| C | 0x228 | 0x226 | run 0x1f3..0x229 | channel_entry_client_1 |
| C | 0x229 | 0x227 | matched |  |
| C | 0x22a | 0x228 | matched |  |
| C | 0x23a | 0x238 | matched | first_channel_setup_1 |
| C | 0x24f | 0x24d | matched | first_channel_setup_2 |
| C | 0x264 | ? | unknown |  |
| C | 0x2b2 | 0x2af | matched |  |
| C | 0x2da | 0x2d8 | matched | field_entered_2 |
| C | 0x407 | ? | unknown | protected_check_6min |
| C | 0x41f | 0x41e | matched | join_log_a |
| C | 0x420 | 0x41f | matched | equipment_log |
| C | 0x421 | 0x420 | matched | join_log_ack |
| C | 0x422 | 0x421 | matched | stats_log |
| C | 0x424 | 0x423 | run 0x422..0x425 | resource_usage_report |
| C | 0x425 | 0x424 | matched | join_log_money |
| C | 0x42a | 0x429 | matched | pong |
| S | 0x0 | 0x0 | matched | login_result |
| S | 0xb | 0xb | run 0x0..0xd | world_list |
| S | 0xd | 0xd | matched | login_auth |
| S | 0xe | 0xe | matched | select_world_result |
| S | 0xf | 0xf | run 0xe..0x11 | character_list |
| S | 0x10 | 0x10 | run 0xe..0x11 | channel_server_addresses_login |
| S | 0x11 | 0x11 | matched | select_channel_result |
| S | 0x19 | 0x19 | run 0x11..0x1b | channel_server_addresses |
| S | 0x1a | 0x1a | run 0x11..0x1b | login_ping |
| S | 0x1b | 0x1b | matched | debug_register_check |
| S | 0x1c | 0x1c | run 0x1b..0x1e | channel_entry |
| S | 0x1e | 0x1e | matched | channel_entry |
| S | 0x20 | 0x20 | matched | report_request |
| S | 0x21 | 0x21 | matched | login_session |
| S | 0x23 | 0x23 | run 0x21..0x2b | login_session |
| S | 0x2b | 0x2b | matched | program_file_check_list |
| S | 0x2c | 0x2c | run 0x2b..0x2e | data_file_check_list |
| S | 0x2e | 0x2e | matched | channel_entry |
| S | 0x31 | 0x31 | matched | login_session |
| S | 0x32 | 0x32 | matched | opcode_table |
| S | 0x39 | 0x39 | run 0x32..0x3c | server_settings |
| S | 0x3a | 0x3a | run 0x32..0x3c | server_rules |
| S | 0x3c | 0x3c | matched | device_stamp_issue |
| S | 0x43 | 0x43 | matched | file_check_ack |
| S | 0x44 | 0x44 | matched | channel_status |
| S | 0x4d | 0x4d | matched | login_session |
| S | 0x4f | 0x4f | matched | client_state_poll |
| S | 0x61 | 0x61 | matched | login_screen_theme |
| S | 0x72 | 0x72 | matched | minute_tick |
| S | 0x7e | 0x7e | matched | own_stat_changed |
| S | 0x80 | 0x80 | matched | own_buffs_reset |
| S | 0x82 | 0x82 | matched | field_init_2 |
| S | 0x8b | 0x8b | matched | character_records |
| S | 0x94 | 0x94 | matched | channel_entry |
| S | 0x95 | 0x95 | matched | channel_entry |
| S | 0x96 | 0x96 | matched | channel_entry |
| S | 0x97 | 0x97 | matched | channel_entry |
| S | 0x98 | 0x98 | matched | channel_entry |
| S | 0xa4 | 0xa4 | run 0x98..0xa9 | character_info |
| S | 0xa9 | 0xa9 | matched | channel_entry |
| S | 0xab | ? | unknown | channel_entry |
| S | 0xad | 0xac | matched | channel_entry |
| S | 0xae | 0xad | run 0xad..0xbe | broadcast_message |
| S | 0xbe | 0xbd | matched | channel_entry |
| S | 0xc1 | 0xc0 | run 0xbe..0xc6 | server_hour |
| S | 0xc6 | 0xc5 | matched | channel_entry |
| S | 0xcb | 0xca | matched | channel_entry |
| S | 0xe5 | 0xe4 | matched | channel_entry |
| S | 0xfe | 0xfd | matched | channel_entry |
| S | 0x10e | 0x10b | matched | channel_entry |
| S | 0x113 | 0x110 | matched | channel_entry |
| S | 0x118 | 0x115 | matched | channel_entry |
| S | 0x12c | 0x129 | matched | channel_entry |
| S | 0x131 | 0x12e | run 0x12c..0x138 | channel_entry |
| S | 0x137 | 0x134 | run 0x12c..0x138 | channel_entry |
| S | 0x138 | 0x135 | matched | channel_entry |
| S | 0x13c | 0x139 | matched | channel_entry |
| S | 0x149 | 0x146 | matched | channel_entry |
| S | 0x156 | 0x153 | matched | channel_entry |
| S | 0x165 | 0x162 | matched | client_value_check |
| S | 0x166 | 0x163 | run 0x165..0x16b | server_time |
| S | 0x16b | 0x168 | matched | channel_entry |
| S | 0x16c | 0x169 | matched | channel_entry |
| S | 0x16d | 0x16a | matched | channel_entry |
| S | 0x180 | 0x17d | matched | field_init_7 |
| S | 0x183 | 0x180 | matched | channel_entry |
| S | 0x184 | ? | unknown | channel_entry |
| S | 0x18c | 0x188 | matched | timer_7min |
| S | 0x194 | 0x190 | matched | session_log_id |
| S | 0x19f | 0x19b | run 0x194..0x1a5 | sign_in_time |
| S | 0x1a5 | 0x1a1 | matched | channel_entry |
| S | 0x1a8 | 0x1a4 | matched | channel_entry |
| S | 0x1a9 | 0x1a5 | run 0x1a8..0x1ca | set_field |
| S | 0x1b8 | 0x1b4 | run 0x1a8..0x1ca | change_channel_refused |
| S | 0x1c0 | 0x1bc | run 0x1a8..0x1ca | message_box_enter_field |
| S | 0x1ca | 0x1c6 | matched | channel_entry |
| S | 0x1f4 | 0x1f0 | matched | field_init_9 |
| S | 0x1fa | 0x1f6 | matched | field_init_1 |
| S | 0x209 | 0x205 | matched | field_user_records |
| S | 0x20f | 0x20b | matched | field_init_3 |
| S | 0x211 | 0x20d | matched | field_init_4 |
| S | 0x215 | 0x211 | run 0x211..0x22e | field_init_10 |
| S | 0x216 | 0x212 | run 0x211..0x22e | field_init_11 |
| S | 0x22d | 0x229 | run 0x211..0x22e | user_enter_field |
| S | 0x22e | 0x22a | matched | user_leave_field |
| S | 0x22f | 0x22b | run 0x22e..0x23d | field_chat |
| S | 0x23d | 0x239 | matched | shop_in_field |
| S | 0x23f | 0x23b | run 0x23d..0x26f | user_scroll_effect |
| S | 0x26f | 0x26b | matched | field_init_6 |
| S | 0x279 | 0x276 | matched | user_field_ready |
| S | 0x281 | 0x27e | run 0x279..0x2b3 | pet_enter_field |
| S | 0x282 | 0x27f | run 0x279..0x2b3 | pet_move |
| S | 0x283 | 0x280 | run 0x279..0x2b3 | pet_action |
| S | 0x29d | 0x29a | run 0x279..0x2b3 | user_move |
| S | 0x2a8 | 0x2a5 | run 0x279..0x2b3 | user_melee_attack |
| S | 0x2a9 | 0x2a6 | run 0x279..0x2b3 | user_ranged_attack |
| S | 0x2aa | 0x2a7 | run 0x279..0x2b3 | user_magic_attack |
| S | 0x2b0 | 0x2ad | run 0x279..0x2b3 | user_emotion |
| S | 0x2b2 | 0x2af | run 0x279..0x2b3 | user_effect_item |
| S | 0x2b3 | 0x2b0 | matched | user_title_item |
| S | 0x2b7 | 0x2b4 | run 0x2b3..0x2b9 | user_chair |
| S | 0x2b8 | 0x2b5 | run 0x2b3..0x2b9 | user_look_changed |
| S | 0x2b9 | 0x2b6 | matched | user_effect |
| S | 0x2ba | 0x2b7 | run 0x2b9..0x2bb | user_buffs_set |
| S | 0x2bb | 0x2b8 | matched | user_buffs_reset |
| S | 0x2bd | ? | unknown | user_guild_info |
| S | 0x314 | 0x310 | matched | field_init_8 |
| S | 0x327 | 0x323 | matched | channel_entry |
| S | 0x340 | 0x33c | matched | screen_resolution_request |
| S | 0x36b | ? | unknown | day_changed |
| S | 0x370 | 0x36b | matched | own_value_3fbc |
| S | 0x381 | 0x37c | run 0x370..0x384 | protected_check_6min_answer |
| S | 0x384 | 0x37f | matched | field_init_5 |
| S | 0x39d | 0x398 | matched | ignored_by_client |
| S | 0x452 | 0x44e | content | npc_enter_field |
| S | 0x454 | 0x450 | content | npc_control |
| S | 0x456 | ? | unknown | npc_action |
| S | 0x471 | ? | unknown | drop_enter_field |
| S | 0x472 | ? | unknown | drop_leave_field |
| S | 0x575 | 0x573 | matched | channel_entry |
| S | 0x579 | 0x577 | matched | mini_room_left |
| S | 0x57a | 0x578 | matched | mini_room_result |
| S | 0x57b | 0x579 | run 0x57a..0x5ac | shop_item_list |
| S | 0x5ac | 0x5aa | matched | key_check_start |
| S | 0x5cb | 0x5c9 | matched | channel_entry |
| S | 0x5d4 | 0x5d2 | matched | table_update |
| S | 0x5f5 | 0x5f3 | matched | key_bindings |
| S | 0x5f6 | 0x5f4 | run 0x5f5..0x62e | key_preset_selected_1 |
| S | 0x5f7 | 0x5f5 | run 0x5f5..0x62e | key_preset_selected_2 |
| S | 0x62d | 0x62b | run 0x5f5..0x62e | ten_minute_tick |
| S | 0x62e | 0x62c | matched | ping |
