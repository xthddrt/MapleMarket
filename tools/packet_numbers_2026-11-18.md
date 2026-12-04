# Message numbers before and after the 2026-11-18 game update

Made by `tools/remap_packets.py` from every client-server recording of 2026-11-17 (8, sandbox-5-20261117-*) against
every one of 2026-11-18 after the update (3, sandbox-5-20261118-124354, -125833, -134341): 212 of 218 messages placed (207 by the tool, 5 more checked later against the
field-level layouts; one run placement, C 0x2b2, corrected)
(those seen before, and those client-server names but the recordings before didn't have, by their run). Two checked
by hand: S npc_action 0x456 -> 0x452 (its NPC objects are NPCs the server announced, S 0x44e, as before) and the
C 6-minute check 0x407 -> 0x406 (every 6.0 min, answered by S 0x37c in 37-174 ms, as before). Names: client-server's
traffic/protocol.py (its numbers are the ones before); its traffic/renumbering/2026-11-18.json is this table.
Checked on the day's bodies too: set field, a player entering / leaving, the shop's sign, header and list
(tests/test_opcodes_20261118.py (removed 2026-12-03: a superseded build; git history)), the client's enter portal.
MapleMarket reads: S 0x1a5 0x229 0x22a 0x1b4 0x578 0x579, C 0xd3 (packet_numbers.py, the set "2026-11-18").

Unknown: the `?` rows (too rare to place, or where a run changes: the item drops 0x471 / 0x472 among them).

## Runs

| dir | before | shift |
|---|---|---|
| C | 0x70..0x186 | +0 |
| C | 0x191..0x2da | -2 |
| C | 0x407..0x42a | -1 |
| S | 0x0..0xa9 | +0 |
| S | 0xad..0xfe | -1 |
| S | 0x113..0x183 | -3 |
| S | 0x18c..0x26f | -4 |
| S | 0x279..0x2bb | -3 |
| S | 0x314..0x340 | -4 |
| S | 0x370..0x39d | -5 |
| S | 0x452..0x456 | -4 |
| S | 0x579..0x62e | -2 |


## Every message

| dir | before | after | how | name |
|---|---|---|---|---|
| C | 0x70 | 0x70 | matched | client_context_report |
| C | 0x71 | 0x71 | run 0x70..0x7d | login_connect_marker |
| C | 0x72 | 0x72 | run 0x70..0x7d | patcher_log_report |
| C | 0x73 | 0x73 | run 0x70..0x7d | passport_login |
| C | 0x75 | 0x75 | run 0x70..0x7d | select_world |
| C | 0x76 | 0x76 | run 0x70..0x7d | client_environment |
| C | 0x77 | 0x77 | run 0x70..0x7d | file_check_report |
| C | 0x78 | 0x78 | run 0x70..0x7d | hardware_identity |
| C | 0x79 | 0x79 | run 0x70..0x7d | select_character |
| C | 0x7a | 0x7a | run 0x70..0x7d | login_session |
| C | 0x7d | 0x7d | matched | channel_enter |
| C | 0x80 | 0x80 | run 0x7d..0x9b | world_list_request |
| C | 0x8f | 0x8f | run 0x7d..0x9b | client_event_log |
| C | 0x96 | 0x96 | run 0x7d..0x9b | login_session |
| C | 0x9b | 0x9b | matched | login_pong |
| C | 0x9c | 0x9c | matched | debug_register_report |
| C | 0xa1 | 0xa1 | run 0x9c..0xa3 | login_session |
| C | 0xa2 | 0xa2 | run 0x9c..0xa3 | file_list_result |
| C | 0xa3 | 0xa3 | matched | data_file_list_report |
| C | 0xa4 | 0xa4 | matched | data_file_path_report |
| C | 0xa6 | 0xa6 | matched | login_session |
| C | 0xb9 | 0xb9 | matched | device_stamp |
| C | 0xba | 0xba | matched | input_idle_flag |
| C | 0xbc | 0xbc | run 0xba..0xc5 | channel_status_request |
| C | 0xbe | 0xbe | run 0xba..0xc5 | hourly_activity_summary |
| C | 0xc1 | 0xc1 | run 0xba..0xc5 | login_session |
| C | 0xc5 | 0xc5 | matched | client_state_poll_answer |
| C | 0xd3 | 0xd3 | matched | enter_portal |
| C | 0xd4 | 0xd4 | matched | change_channel |
| C | 0xdb | 0xdb | matched | move |
| C | 0xde | 0xde | matched | field_entered_1 |
| C | 0xef | 0xef | run 0xde..0x13f | set_title_item |
| C | 0x13f | 0x13f | matched | sent_packet_counter |
| C | 0x14e | 0x14e | matched | floor_portal |
| C | 0x153 | 0x153 | run 0x14e..0x155 | quest_action |
| C | 0x155 | 0x155 | matched | own_buffs_changed_ack |
| C | 0x161 | 0x161 | matched | screen_resolution |
| C | 0x177 | 0x177 | matched | client_value_check_answer |
| C | 0x181 | 0x181 | matched | mini_room_action |
| C | 0x186 | 0x186 | matched | field_entered_3 |
| C | 0x191 | 0x18f | content |  |
| C | 0x194 | 0x192 | content |  |
| C | 0x196 | 0x194 | matched | field_entered_4 |
| C | 0x1a7 | 0x1a5 | matched | skill_check_report |
| C | 0x1c3 | 0x1c1 | run 0x1a7..0x1ef | own_character_report |
| C | 0x1ef | 0x1ed | matched | event_report |
| C | 0x1f0 | 0x1ee | run 0x1ef..0x2da |  |
| C | 0x1f1 | 0x1ef | run 0x1ef..0x2da |  |
| C | 0x1f3 | 0x1f1 | run 0x1ef..0x2da | key_sequence_fingerprint |
| C | 0x1f9 | 0x1f7 | run 0x1ef..0x2da | decoy_report |
| C | 0x1fa | 0x1f8 | run 0x1ef..0x2da, not seen before | decoy_report |
| C | 0x1fe | 0x1fc | run 0x1ef..0x2da | character_info_request |
| C | 0x202 | 0x200 | run 0x1ef..0x2da, not seen before | decoy_report |
| C | 0x228 | 0x226 | run 0x1ef..0x2da | channel_entry_client_1 |
| C | 0x229 | 0x227 | run 0x1ef..0x2da |  |
| C | 0x22a | 0x228 | run 0x1ef..0x2da |  |
| C | 0x233 | 0x231 | run 0x1ef..0x2da | snapshot_programs |
| C | 0x234 | 0x232 | run 0x1ef..0x2da | snapshot_services |
| C | 0x235 | 0x233 | run 0x1ef..0x2da | snapshot_connections |
| C | 0x23a | 0x238 | run 0x1ef..0x2da | first_channel_setup_1 |
| C | 0x24f | 0x24d | run 0x1ef..0x2da | first_channel_setup_2 |
| C | 0x264 | 0x262 | run 0x1ef..0x2da |  |
| C | 0x265 | 0x263 | run 0x1ef..0x2da, not seen before | performance_report |
| C | 0x266 | 0x264 | run 0x1ef..0x2da, not seen before | protected_token_report |
| C | 0x267 | 0x265 | run 0x1ef..0x2da, not seen before | protected_token_ack |
| C | 0x286 | 0x284 | run 0x1ef..0x2da, not seen before | key_event_log |
| C | 0x2a5 | 0x2a3 | run 0x1ef..0x2da | session_activity_log |
| C | 0x2b2 | 0x2af | checked: the 3 post-update messages carry 0x2af; the 0x2af builder writes the old 0x2b2's layout (u32, u32 count, u32 list); the run said 0x2b0, wrongly | object_list_report |
| C | 0x2b3 | 0x2b0 | checked: the only 0x2b0 builders write one str, like old 0x2b3 |  |
| C | 0x2da | 0x2d8 | matched | field_entered_2 |
| C | 0x2e7 | ? | unknown |  |
| C | 0x326 | ? | unknown, not seen before | npc_action_from_controller |
| C | 0x407 | 0x406 | checked: every 6.0 min, answered by S 0x37c in 37-174 ms, as 0x407 by S 0x381 in 36-179 ms before; 20 bytes on both days | protected_check_6min |
| C | 0x41f | 0x41e | matched | join_log_a |
| C | 0x420 | 0x41f | matched | equipment_log |
| C | 0x421 | 0x420 | matched | join_log_ack |
| C | 0x422 | 0x421 | matched | stats_log |
| C | 0x424 | 0x423 | run 0x422..0x425 | resource_usage_report |
| C | 0x425 | 0x424 | matched | join_log_money |
| C | 0x42a | 0x429 | matched | pong |
| S | 0x0 | 0x0 | below 0xb, which didn't move | login_result |
| S | 0xb | 0xb | matched | world_list |
| S | 0xd | 0xd | run 0xb..0x1b | login_auth |
| S | 0xe | 0xe | run 0xb..0x1b | select_world_result |
| S | 0xf | 0xf | run 0xb..0x1b | character_list |
| S | 0x10 | 0x10 | run 0xb..0x1b | channel_server_addresses_login |
| S | 0x11 | 0x11 | run 0xb..0x1b | select_channel_result |
| S | 0x19 | 0x19 | run 0xb..0x1b | channel_server_addresses |
| S | 0x1a | 0x1a | run 0xb..0x1b | login_ping |
| S | 0x1b | 0x1b | matched | debug_register_check |
| S | 0x1c | 0x1c | run 0x1b..0x1e | channel_entry |
| S | 0x1d | 0x1d | run 0x1b..0x1e, not seen before | protected_token_answer |
| S | 0x1e | 0x1e | matched | channel_entry |
| S | 0x20 | 0x20 | matched | report_request |
| S | 0x21 | 0x21 | run 0x20..0x2e | login_session |
| S | 0x23 | 0x23 | run 0x20..0x2e | login_session |
| S | 0x2b | 0x2b | run 0x20..0x2e | program_file_check_list |
| S | 0x2c | 0x2c | run 0x20..0x2e | data_file_check_list |
| S | 0x2e | 0x2e | matched | channel_entry |
| S | 0x31 | 0x31 | run 0x2e..0x32 | login_session |
| S | 0x32 | 0x32 | matched | opcode_table |
| S | 0x39 | 0x39 | run 0x32..0x3c | server_settings |
| S | 0x3a | 0x3a | run 0x32..0x3c | server_rules |
| S | 0x3c | 0x3c | matched | device_stamp_issue |
| S | 0x40 | 0x40 | run 0x3c..0x4f | snapshot_request_3 |
| S | 0x41 | 0x41 | run 0x3c..0x4f | snapshot_request_4 |
| S | 0x42 | 0x42 | run 0x3c..0x4f | snapshot_request_5 |
| S | 0x43 | 0x43 | run 0x3c..0x4f | file_check_ack |
| S | 0x44 | 0x44 | run 0x3c..0x4f | channel_status |
| S | 0x4d | 0x4d | run 0x3c..0x4f | login_session |
| S | 0x4f | 0x4f | matched | client_state_poll |
| S | 0x61 | 0x61 | run 0x4f..0x72 | login_screen_theme |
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
| S | 0xae | 0xad | matched | broadcast_message |
| S | 0xbe | 0xbd | matched | channel_entry |
| S | 0xc1 | 0xc0 | matched | server_hour |
| S | 0xc6 | 0xc5 | matched | channel_entry |
| S | 0xcb | 0xca | matched | channel_entry |
| S | 0xe5 | 0xe4 | run 0xcb..0xfe | channel_entry |
| S | 0xfe | 0xfd | matched | channel_entry |
| S | 0x10e | 0x10b | checked: body identical to the single distinct old body; case 0x10b calls 0x2db0c00 | channel_entry |
| S | 0x10f | ? | unknown | snapshot_request_2 |
| S | 0x113 | 0x110 | matched | channel_entry |
| S | 0x118 | 0x115 | run 0x113..0x156 | channel_entry |
| S | 0x12c | 0x129 | run 0x113..0x156 | channel_entry |
| S | 0x131 | 0x12e | run 0x113..0x156 | channel_entry |
| S | 0x137 | 0x134 | run 0x113..0x156 | channel_entry |
| S | 0x138 | 0x135 | run 0x113..0x156 | channel_entry |
| S | 0x13c | 0x139 | run 0x113..0x156 | channel_entry |
| S | 0x149 | 0x146 | run 0x113..0x156 | channel_entry |
| S | 0x156 | 0x153 | matched | channel_entry |
| S | 0x165 | 0x162 | matched | client_value_check |
| S | 0x166 | 0x163 | run 0x165..0x16b | server_time |
| S | 0x168 | 0x165 | run 0x165..0x16b, not seen before | world |
| S | 0x16b | 0x168 | matched | channel_entry |
| S | 0x16c | 0x169 | matched | channel_entry |
| S | 0x16d | 0x16a | run 0x16c..0x180 | channel_entry |
| S | 0x16e | 0x16b | run 0x16c..0x180 | snapshot_request_1 |
| S | 0x180 | 0x17d | matched | field_init_7 |
| S | 0x183 | 0x180 | content | channel_entry |
| S | 0x184 | ? | unknown | channel_entry |
| S | 0x18c | 0x188 | matched | timer_7min |
| S | 0x194 | 0x190 | matched | session_log_id |
| S | 0x19f | 0x19b | matched | sign_in_time |
| S | 0x1a5 | 0x1a1 | matched | channel_entry |
| S | 0x1a8 | 0x1a4 | matched | channel_entry |
| S | 0x1a9 | 0x1a5 | matched | set_field |
| S | 0x1b8 | 0x1b4 | matched | change_channel_refused |
| S | 0x1c0 | 0x1bc | run 0x1b8..0x1ca | message_box_enter_field |
| S | 0x1ca | 0x1c6 | matched | channel_entry |
| S | 0x1f4 | 0x1f0 | matched | field_init_9 |
| S | 0x1fa | 0x1f6 | matched | field_init_1 |
| S | 0x209 | 0x205 | matched | field_user_records |
| S | 0x20f | 0x20b | matched | field_init_3 |
| S | 0x211 | 0x20d | matched | field_init_4 |
| S | 0x215 | 0x211 | run 0x211..0x22d | field_init_10 |
| S | 0x216 | 0x212 | run 0x211..0x22d | field_init_11 |
| S | 0x22d | 0x229 | matched | user_enter_field |
| S | 0x22e | 0x22a | matched | user_leave_field |
| S | 0x22f | 0x22b | run 0x22e..0x23d | field_chat |
| S | 0x23d | 0x239 | matched | shop_in_field |
| S | 0x23f | 0x23b | run 0x23d..0x26f | user_scroll_effect |
| S | 0x26f | 0x26b | matched | field_init_6 |
| S | 0x279 | 0x276 | matched | user_field_ready |
| S | 0x281 | 0x27e | matched | pet_enter_field |
| S | 0x282 | 0x27f | matched | pet_move |
| S | 0x283 | 0x280 | run 0x282..0x29d | pet_action |
| S | 0x29d | 0x29a | matched | user_move |
| S | 0x2a8 | 0x2a5 | run 0x29d..0x2b3 | user_melee_attack |
| S | 0x2a9 | 0x2a6 | run 0x29d..0x2b3 | user_ranged_attack |
| S | 0x2aa | 0x2a7 | run 0x29d..0x2b3 | user_magic_attack |
| S | 0x2b0 | 0x2ad | run 0x29d..0x2b3 | user_emotion |
| S | 0x2b2 | 0x2af | run 0x29d..0x2b3 | user_effect_item |
| S | 0x2b3 | 0x2b0 | matched | user_title_item |
| S | 0x2b7 | 0x2b4 | run 0x2b3..0x2b9 | user_chair |
| S | 0x2b8 | 0x2b5 | run 0x2b3..0x2b9 | user_look_changed |
| S | 0x2b9 | 0x2b6 | matched | user_effect |
| S | 0x2ba | 0x2b7 | matched | user_buffs_set |
| S | 0x2bb | 0x2b8 | matched | user_buffs_reset |
| S | 0x2bd | ? | unknown | user_guild_info |
| S | 0x314 | 0x310 | matched | field_init_8 |
| S | 0x327 | 0x323 | matched | channel_entry |
| S | 0x340 | 0x33c | matched | screen_resolution_request |
| S | 0x36b | ? | unknown | day_changed |
| S | 0x370 | 0x36b | matched | own_value_3fbc |
| S | 0x381 | 0x37c | matched | protected_check_6min_answer |
| S | 0x384 | 0x37f | matched | field_init_5 |
| S | 0x39d | 0x398 | matched | ignored_by_client |
| S | 0x452 | 0x44e | matched | npc_enter_field |
| S | 0x454 | 0x450 | matched | npc_control |
| S | 0x456 | 0x452 | checked: the NPC objects it acts on are NPCs the server announced (S 0x44e), 3/3, as 0x456 in 0x452 before; 12 bytes on both days | npc_action |
| S | 0x471 | 0x46d | checked: the old layout plus one block (enter handler 0x17a6e30, block 0x17b142a), 152/152 | drop_enter_field |
| S | 0x472 | 0x470 | checked: its drop ids entered earlier in 0x46d; layout unchanged | drop_leave_field |
| S | 0x575 | 0x573 | checked: body identical to the single distinct old body | channel_entry |
| S | 0x579 | 0x577 | matched | mini_room_left |
| S | 0x57a | 0x578 | matched | mini_room_result |
| S | 0x57b | 0x579 | matched | shop_item_list |
| S | 0x5ac | 0x5aa | run 0x57b..0x5cb | key_check_start |
| S | 0x5cb | 0x5c9 | matched | channel_entry |
| S | 0x5d4 | 0x5d2 | run 0x5cb..0x5f5 | table_update |
| S | 0x5f5 | 0x5f3 | matched | key_bindings |
| S | 0x5f6 | 0x5f4 | run 0x5f5..0x62d | key_preset_selected_1 |
| S | 0x5f7 | 0x5f5 | run 0x5f5..0x62d | key_preset_selected_2 |
| S | 0x62c | 0x62a | run 0x5f5..0x62d, not seen before | connection_ten_minutes |
| S | 0x62d | 0x62b | matched | ten_minute_tick |
| S | 0x62e | 0x62c | matched | ping |
