import datetime
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

import sessions


def utc_iso(ms, sep="T"):
    dt = datetime.datetime.fromtimestamp(ms / 1000, datetime.UTC)
    return dt.isoformat(sep=sep).replace("+00:00", "Z" if sep == "T" else "+00:00")


class SessionsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "workspace"
        self.root.mkdir()
        self.db_path = Path(self.temp.name) / "sessions.db"
        self.date = datetime.date(2026, 8, 7)
        self.start, self.end = sessions.day_bounds(self.date)
        self.db = sqlite3.connect(self.db_path)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            create table session_v2 (
                id text primary key, title text, directory text, parent_id text,
                time_created integer, time_updated integer, time_archived integer
            );
            create table session_message (
                id text, session_id text, seq integer, type text, data text,
                time_created integer
            );
        """)
        # agy 侧测试环境
        self.agy_dir = Path(self.temp.name) / "agy"
        (self.agy_dir / "brain").mkdir(parents=True)
        self.agy_db_path = self.agy_dir / "conversation_summaries.db"
        self.agy = sqlite3.connect(self.agy_db_path)
        self.addCleanup(self.agy.close)
        self.agy.executescript("""
            create table conversation_summaries (
                conversation_id text primary key, title text, workspace_uris text,
                last_modified_time text, step_count integer, parent_conversation_id text
            );
        """)

    # ---------- opencode 数据构造 ----------

    def add_session(self, sid, directory=None, archived=None, parent=None, title="开发"):
        self.db.execute(
            "insert into session_v2 values (?, ?, ?, ?, ?, ?, ?)",
            (sid, title, str(directory or self.root), parent,
             self.start - 86400000, self.end + 86400000, archived),
        )

    def add_message(self, sid, text, when=None, seq=0):
        self.add_user_message(sid, text, when, seq)

    def add_user_message(self, sid, text, when=None, seq=0):
        self.db.execute(
            "insert into session_message values (?, ?, ?, ?, ?, ?)",
            (f"msg-{sid}-{seq}", sid, seq, "user", json.dumps({"text": text}),
             self.start + 1000 if when is None else when),
        )

    def add_assistant_message(self, sid, payload, when=None, seq=0):
        self.db.execute(
            "insert into session_message values (?, ?, ?, ?, ?, ?)",
            (f"msg-{sid}-{seq}", sid, seq, "assistant", json.dumps(payload),
             self.start + 1000 if when is None else when),
        )

    def add_part_table(self):
        self.db.executescript("""
            create table session_part (
                message_id text, session_id text, ordinal integer, type text,
                call_id text, time_created integer, time_updated integer, data text
            );
        """)

    def add_parts(self, sid, mid, parts):
        """parts: [(ordinal, type, data_dict), ...] 按给定顺序插入以检验排序。"""
        for ordinal, ptype, data in parts:
            self.db.execute(
                "insert into session_part values (?, ?, ?, ?, ?, ?, ?, ?)",
                (mid, sid, ordinal, ptype, None,
                 self.start + 1000, self.start + 1000, json.dumps(data)),
            )

    # ---------- agy 数据构造 ----------

    def make_step(self, ms, type_, content=None, step_index=0, **extra):
        step = {"step_index": step_index, "type": type_, "status": "DONE",
                "created_at": utc_iso(ms)}
        if content is not None:
            step["content"] = content
        step.update(extra)
        return step

    def write_agy_transcript(self, cid, steps, filename="transcript_full.jsonl"):
        logs = self.agy_dir / "brain" / cid / ".system_generated" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        with open(logs / filename, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(step, ensure_ascii=False) + "\n" for step in steps)

    def add_agy_conversation(self, cid, title="开发", workspace=None, parent="",
                             step_count=1, last_modified=None, steps=(),
                             filename="transcript_full.jsonl"):
        if workspace == "EMPTY":
            ws_json = "[]"
        else:
            ws_json = json.dumps([f"file://{workspace or self.root}"])
        lmt = last_modified or utc_iso(self.end + 3600000, sep=" ")
        self.agy.execute(
            "insert into conversation_summaries values (?, ?, ?, ?, ?, ?)",
            (cid, title, ws_json, lmt, step_count, parent),
        )
        self.agy.commit()
        if steps:
            self.write_agy_transcript(cid, steps, filename)
        return cid

    # ---------- 执行 ----------

    def run_script(self, *args):
        self.db.commit()
        self.agy.commit()
        return subprocess.run(
            [sys.executable, "-B", str(Path(sessions.__file__).resolve()),
             "--db", str(self.db_path), "--agy-dir", str(self.agy_dir), *args],
            cwd=self.root, capture_output=True, text=True, check=False,
        )

    def collect(self, *args, source="opencode"):
        result = self.run_script("--source", source,
                                 "--date", self.date.isoformat(), *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def at(self, hh, mm=0, ss=0, day=0):
        d = self.date + datetime.timedelta(days=day)
        return int(datetime.datetime.combine(
            d, datetime.time(hh, mm, ss)).timestamp() * 1000)

    # ---------- 原有测试（适配 --source / session_message.id） ----------

    def test_archived_session_is_collected_without_changing_database(self):
        self.add_session("archived", archived=self.end + 1)
        self.add_message("archived", "归档前的工作")
        self.db.commit()
        before = self.db_path.read_bytes()
        self.assertIn("归档前的工作", self.collect())
        self.assertEqual(self.db_path.read_bytes(), before)

    def test_default_directory_includes_nested_repositories_not_prefix_siblings(self):
        nested = self.root / "font"
        sibling = self.root.with_name("workspace-other")
        for sid, directory in (("root", self.root), ("nested", nested), ("sibling", sibling)):
            self.add_session(sid, directory)
            self.add_message(sid, f"素材-{sid}")
        output = self.collect()
        self.assertIn("素材-root", output)
        self.assertIn("素材-nested", output)
        self.assertIn(f"目录：`{nested}`", output)
        self.assertNotIn("素材-sibling", output)

    def test_explicit_directory_does_not_include_ancestor_workspace(self):
        nested = self.root / "font"
        self.add_session("root")
        self.add_message("root", "工作区素材")
        self.add_session("nested", nested / "cpp")
        self.add_message("nested", "仓库素材")
        output = self.collect("--dir", str(nested))
        self.assertIn("仓库素材", output)
        self.assertNotIn("工作区素材", output)

    def test_repeated_directory_option_collects_both_roots(self):
        for sid in ("font", "tpu", "other"):
            self.add_session(sid, self.root / sid / "nested")
            self.add_message(sid, f"素材-{sid}")
        output = self.collect("--dir", str(self.root / "font"),
                              "--dir", str(self.root / "tpu"))
        self.assertIn("素材-font", output)
        self.assertIn("素材-tpu", output)
        self.assertNotIn("素材-other", output)

    def test_all_directories_includes_external_directory(self):
        external = self.root.with_name("external")
        self.add_session("external", external)
        self.add_message("external", "外部目录素材")
        output = self.collect("--all-dirs")
        self.assertIn(f"## {external}", output)
        self.assertIn("外部目录素材", output)

    def test_date_bounds_include_start_and_exclude_next_midnight(self):
        self.add_session("bounds")
        for seq, (when, text) in enumerate((
            (self.start - 1, "前一天素材"), (self.start, "当天零点素材"),
            (self.end - 1, "当天末尾素材"), (self.end, "后一天素材"),
        )):
            self.add_message("bounds", text, when, seq)
        output = self.collect()
        self.assertIn("当天零点素材", output)
        self.assertIn("当天末尾素材", output)
        self.assertNotIn("前一天素材", output)
        self.assertNotIn("后一天素材", output)

    def test_session_without_target_date_messages_is_not_collected(self):
        self.add_session("later")
        self.add_message("later", "后续工作", self.end)
        self.assertIn("会话：0 个", self.collect())

    def test_children_are_excluded_unless_requested(self):
        self.add_session("child", parent="parent")
        self.add_message("child", "子代理素材")
        self.assertNotIn("子代理素材", self.collect())
        self.assertIn("子代理素材", self.collect("--include-children"))

    def test_daily_report_sessions_remain_excluded(self):
        self.add_session("report", title="写日报")
        self.add_message("report", "日报重复素材")
        self.assertNotIn("日报重复素材", self.collect())

    def test_symlink_directory_matches_real_directory(self):
        alias = self.root.with_name("alias")
        alias.symlink_to(self.root, target_is_directory=True)
        self.add_session("alias", alias / "font")
        self.add_message("alias", "符号链接素材")
        self.assertIn("符号链接素材", self.collect("--dir", str(self.root)))

    # ---------- opencode session_part ----------

    def test_session_part_texts_ordered_by_seq_and_ordinal(self):
        self.add_part_table()
        self.add_session("parts")
        self.add_user_message("parts", "用户提问", seq=0)
        self.add_assistant_message("parts", {"content": []}, seq=1)
        self.add_parts("parts", "msg-parts-1", [
            (2, "tool", {"type": "tool", "name": "shell"}),
            (0, "text", {"type": "text", "text": "第一段"}),
            (1, "text", {"type": "text", "text": "第二段"}),
        ])
        self.add_assistant_message("parts", {"content": []}, seq=2, when=self.at(9, 30))
        self.add_parts("parts", "msg-parts-2", [
            (0, "text", {"type": "text", "text": "后续消息"}),
        ])
        output = self.collect()
        pos_user = output.index("用户提问")
        pos_a = output.index("第一段")
        pos_b = output.index("第二段")
        pos_c = output.index("后续消息")
        self.assertLess(pos_user, pos_a)
        self.assertLess(pos_a, pos_b)
        self.assertLess(pos_b, pos_c)
        self.assertNotIn("shell", output)

    def test_pure_tool_assistant_message_is_skipped_and_warned(self):
        self.add_part_table()
        self.add_session("tools")
        self.add_user_message("tools", "用户提问", seq=0)
        self.add_assistant_message("tools", {"content": []}, seq=1)
        self.add_parts("tools", "msg-tools-1", [
            (0, "tool", {"type": "tool", "name": "shell"}),
            (1, "reasoning", {"type": "reasoning", "text": "思考内容"}),
        ])
        result = self.run_script("--source", "opencode", "--date", self.date.isoformat())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("思考内容", result.stdout)
        self.assertIn("用户提问", result.stdout)
        self.assertIn("WARNING", result.stderr)
        self.assertIn("assistant", result.stderr)

    def test_no_warning_when_assistant_text_extracted(self):
        self.add_part_table()
        self.add_session("texts")
        self.add_user_message("texts", "用户提问", seq=0)
        self.add_assistant_message("texts", {"content": []}, seq=1)
        self.add_parts("texts", "msg-texts-1", [
            (0, "tool", {"type": "tool", "name": "shell"}),
            (1, "text", {"type": "text", "text": "助手答复"}),
        ])
        result = self.run_script("--source", "opencode", "--date", self.date.isoformat())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("助手答复", result.stdout)
        self.assertNotIn("WARNING", result.stderr)

    def test_legacy_assistant_content_fallback_without_part_table(self):
        self.add_session("legacy")
        self.add_assistant_message("legacy", {"content": [
            {"type": "text", "text": "旧版正文"},
            {"type": "text", "text": "合成正文", "synthetic": True},
        ]}, seq=0)
        output = self.collect()
        self.assertIn("旧版正文", output)
        self.assertNotIn("合成正文", output)

    def test_part_table_with_legacy_messages_mixed(self):
        self.add_part_table()
        self.add_session("mixed")
        self.add_assistant_message("mixed", {"content": []}, seq=0)
        self.add_parts("mixed", "msg-mixed-0", [
            (0, "text", {"type": "text", "text": "新版正文"}),
        ])
        # 旧版本历史消息：无 part 记录，回退 data.content。
        self.add_assistant_message("mixed", {"content": [
            {"type": "text", "text": "旧版正文"},
        ]}, seq=1, when=self.at(9, 30))
        output = self.collect()
        self.assertIn("新版正文", output)
        self.assertIn("旧版正文", output)
        self.assertLess(output.index("新版正文"), output.index("旧版正文"))

    # ---------- agy 采集 ----------

    def agy_steps(self):
        return [
            self.make_step(self.start + 60000, "USER_INPUT",
                           "<USER_REQUEST>agy 里的用户要求</USER_REQUEST>\n"
                           "<ADDITIONAL_METADATA>\n本地时间信息\n</ADDITIONAL_METADATA>\n"
                           "<USER_SETTINGS_CHANGE>\n模型切换说明\n</USER_SETTINGS_CHANGE>"),
            self.make_step(self.start + 120000, "PLANNER_RESPONSE",
                           "agy 助手结论", thinking="内部思考", tool_calls=[]),
            self.make_step(self.start + 180000, "GENERIC", "系统跟踪内容"),
            self.make_step(self.start + 240000, "SYSTEM_MESSAGE", "系统消息内容"),
        ]

    def test_agy_collects_user_request_and_planner_content(self):
        self.add_agy_conversation("conv-1", title="agy 会话", steps=self.agy_steps())
        output = self.collect(source="agy")
        self.assertIn("# sessions · 2026-08-07 Fri", output)
        self.assertIn("会话：1 个（agy 1）", output)
        self.assertIn("[agy] agy 会话", output)
        self.assertIn("agy 里的用户要求", output)
        self.assertIn("agy 助手结论", output)
        self.assertNotIn("本地时间信息", output)
        self.assertNotIn("模型切换说明", output)
        self.assertNotIn("内部思考", output)
        self.assertNotIn("系统跟踪内容", output)
        self.assertNotIn("系统消息内容", output)

    def test_agy_prefers_transcript_full_over_transcript_jsonl(self):
        steps_full = [self.make_step(self.start + 60000, "USER_INPUT", "full 文件正文")]
        steps_old = [self.make_step(self.start + 60000, "USER_INPUT", "fallback 文件正文")]
        self.add_agy_conversation("conv-full", steps=steps_full)
        self.write_agy_transcript("conv-full", steps_old, filename="transcript.jsonl")
        output = self.collect(source="agy")
        self.assertIn("full 文件正文", output)
        self.assertNotIn("fallback 文件正文", output)

    def test_agy_falls_back_to_transcript_jsonl(self):
        steps = [self.make_step(self.start + 60000, "USER_INPUT", "fallback 文件正文")]
        self.add_agy_conversation("conv-fb", steps=steps, filename="transcript.jsonl")
        output = self.collect(source="agy")
        self.assertIn("fallback 文件正文", output)

    def test_agy_utc_to_local_day_boundary(self):
        steps = [
            self.make_step(self.start - 1, "USER_INPUT", "范围前素材"),
            self.make_step(self.start, "USER_INPUT", "本地零点素材"),
            self.make_step(self.end - 1, "USER_INPUT", "当天末尾素材"),
            self.make_step(self.end, "USER_INPUT", "次日凌晨素材"),
        ]
        self.add_agy_conversation("conv-bounds", steps=steps)
        output = self.collect(source="agy")
        self.assertIn("本地零点素材", output)
        self.assertIn("当天末尾素材", output)
        self.assertNotIn("范围前素材", output)
        self.assertNotIn("次日凌晨素材", output)

    def test_agy_user_input_without_request_tag_strips_system_tags(self):
        steps = [self.make_step(
            self.start + 60000, "USER_INPUT",
            "没有标签的用户输入\n<ADDITIONAL_METADATA>元数据</ADDITIONAL_METADATA>"
            "\n<USER_SETTINGS_CHANGE>设置变更</USER_SETTINGS_CHANGE>")]
        self.add_agy_conversation("conv-notag", steps=steps)
        output = self.collect(source="agy")
        self.assertIn("没有标签的用户输入", output)
        self.assertNotIn("元数据", output)
        self.assertNotIn("设置变更", output)

    def test_agy_duplicate_step_index_keeps_file_order(self):
        steps = [
            self.make_step(self.start + 60000, "PLANNER_RESPONSE",
                           "重复索引前一条", step_index=7),
            self.make_step(self.start + 66000, "PLANNER_RESPONSE",
                           "重复索引后一条", step_index=7),
        ]
        self.add_agy_conversation("conv-dup", steps=steps)
        output = self.collect(source="agy")
        self.assertIn("重复索引前一条", output)
        self.assertIn("重复索引后一条", output)
        self.assertLess(output.index("重复索引前一条"), output.index("重复索引后一条"))

    def test_agy_workspace_uri_with_encoded_characters_matches_dir(self):
        workspace = self.root / "My Dir" / "项目"
        uri = "file://" + urllib.parse.quote(str(workspace))
        self.agy.execute(
            "insert into conversation_summaries values (?, ?, ?, ?, ?, ?)",
            ("conv-uri", "开发", json.dumps([uri]),
             utc_iso(self.end + 3600000, sep=" "), 1, ""),
        )
        self.agy.commit()
        (self.agy_dir / "brain" / "conv-uri" / ".system_generated" / "logs"
         ).mkdir(parents=True)
        with open(self.agy_dir / "brain" / "conv-uri" / ".system_generated" / "logs"
                 / "transcript_full.jsonl", "w", encoding="utf-8") as f:
            f.write(json.dumps(self.make_step(
                self.start + 60000, "USER_INPUT", "编码目录素材"), ensure_ascii=False) + "\n")
        output = self.collect(source="agy")
        self.assertIn("编码目录素材", output)
        self.assertIn(f"目录：`{sessions.normalize_dir(str(workspace))}`", output)
        self.assertNotIn("编码目录素材",
                         self.collect("--dir", str(self.root / "Other"), source="agy"))

    def test_agy_children_excluded_unless_include_children(self):
        steps = [self.make_step(self.start + 60000, "USER_INPUT", "子对话素材")]
        self.add_agy_conversation("conv-child", parent="conv-main", steps=steps)
        self.assertNotIn("子对话素材", self.collect(source="agy"))
        self.assertIn("子对话素材",
                      self.collect("--include-children", source="agy"))

    def test_agy_step_count_zero_is_skipped(self):
        steps = [self.make_step(self.start + 60000, "USER_INPUT", "空会话素材")]
        self.add_agy_conversation("conv-empty", step_count=0, steps=steps)
        self.assertNotIn("空会话素材", self.collect(source="agy"))

    def test_agy_stale_last_modified_skips_transcript(self):
        steps = [self.make_step(self.start + 60000, "USER_INPUT", "过期会话素材")]
        self.add_agy_conversation("conv-stale", steps=steps,
                                  last_modified=utc_iso(self.start - 86400000, sep=" "))
        self.assertNotIn("过期会话素材", self.collect(source="agy"))

    def test_agy_empty_workspace_only_with_all_dirs(self):
        steps = [self.make_step(self.start + 60000, "USER_INPUT", "无工作区素材")]
        self.add_agy_conversation("conv-nows", workspace="EMPTY", steps=steps)
        self.assertNotIn("无工作区素材", self.collect(source="agy"))
        output = self.collect("--all-dirs", source="agy")
        self.assertIn("无工作区素材", output)
        self.assertIn("(no workspace)", output)

    def test_agy_title_excluded_by_default_exclude(self):
        steps = [self.make_step(self.start + 60000, "USER_INPUT", "日报重复素材")]
        self.add_agy_conversation("conv-report", title="写日报", steps=steps)
        self.assertNotIn("日报重复素材", self.collect(source="agy"))

    # ---------- agy 与 opencode 软关联 ----------

    def test_opencode_session_annotated_with_agy_soft_link(self):
        self.add_agy_conversation("conv-link", title="主控会话", steps=[
            self.make_step(self.start + 60000, "USER_INPUT", "主控要求"),
            self.make_step(self.start + 120000, "PLANNER_RESPONSE",
                           "委派给 opencode", tool_calls=[
                               {"name": "run_command",
                                "args": {"CommandLine": "delegate ... ses_deadbeef1234 ..."}},
                           ]),
        ])
        self.add_session("ses_deadbeef1234")
        self.add_user_message("ses_deadbeef1234", "委派实施素材")
        output = self.collect(source="all")
        self.assertIn("[agy] 主控会话", output)
        self.assertIn("[opencode] 开发", output)
        self.assertIn("委派实施素材", output)
        self.assertIn("关联 agy 会话：conv-link", output)
        self.assertIn("会话：2 个（agy 1 / opencode 1）", output)

    def test_all_mode_continues_when_agy_side_missing(self):
        self.add_session("only-oc")
        self.add_user_message("only-oc", "仅 opencode 素材")
        result = self.run_script("--source", "all", "--agy-dir",
                                 str(Path(self.temp.name) / "missing-agy"),
                                 "--date", self.date.isoformat())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("仅 opencode 素材", result.stdout)
        self.assertIn("not found", result.stderr)

    def test_all_mode_errors_when_both_sides_missing(self):
        result = self.run_script("--source", "all", "--db",
                                 str(Path(self.temp.name) / "missing.db"),
                                 "--agy-dir", str(Path(self.temp.name) / "missing-agy"),
                                 "--date", self.date.isoformat())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("都不存在", result.stderr)

    def test_explicit_source_with_missing_side_errors(self):
        result = self.run_script("--source", "agy", "--agy-dir",
                                 str(Path(self.temp.name) / "missing-agy"),
                                 "--date", self.date.isoformat())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not found", result.stderr)

    # ---------- --since / --until ----------

    def test_since_until_pure_dates_equal_date_bounds(self):
        self.add_session("range")
        for seq, (when, text) in enumerate((
            (self.start - 1, "前一天素材"), (self.start, "起点素材"),
            (self.end - 1, "末尾素材"), (self.end, "越界素材"),
        )):
            self.add_message("range", text, when, seq)
        result = self.run_script("--source", "opencode",
                                 "--since", "2026-08-07", "--until", "2026-08-07")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("起点素材", result.stdout)
        self.assertIn("末尾素材", result.stdout)
        self.assertNotIn("前一天素材", result.stdout)
        self.assertNotIn("越界素材", result.stdout)

    def test_since_only_extends_to_end_of_today(self):
        yesterday = self.date - datetime.timedelta(days=1)
        self.add_session("since-only")
        self.add_message("since-only", "今天素材", self.start + 3600000)
        self.db.execute("update session_v2 set time_created=?, time_updated=? where id=?",
                        (self.start - 86400000, self.end + 86400000, "since-only"))
        result = self.run_script("--source", "opencode",
                                 "--since", yesterday.isoformat())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("今天素材", result.stdout)

    def test_until_minute_precision_includes_whole_minute(self):
        self.add_session("minute")
        for seq, (when, text) in enumerate((
            (self.at(9, 29, 59), "九点二十九素材"),
            (self.at(9, 30, 0), "起点素材"),
            (self.at(10, 30, 59), "该分钟末尾素材"),
            (self.at(10, 31, 0), "越界素材"),
        )):
            self.add_message("minute", text, when, seq)
        result = self.run_script("--source", "opencode",
                                 "--since", "2026-08-07 09:30",
                                 "--until", "2026-08-07 10:30")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("起点素材", result.stdout)
        self.assertIn("该分钟末尾素材", result.stdout)
        self.assertNotIn("九点二十九素材", result.stdout)
        self.assertNotIn("越界素材", result.stdout)
        self.assertIn("# sessions · 2026-08-07 Fri 09:30–10:31", result.stdout)

    def test_until_second_precision_includes_whole_second(self):
        self.add_session("second")
        for seq, (when, text) in enumerate((
            (self.at(10, 30, 30), "该秒素材"),
            (self.at(10, 30, 31), "越界素材"),
        )):
            self.add_message("second", text, when, seq)
        result = self.run_script("--source", "opencode",
                                 "--since", "2026-08-07 09:30",
                                 "--until", "2026-08-07 10:30:30")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("该秒素材", result.stdout)
        self.assertNotIn("越界素材", result.stdout)

    def test_since_until_accepts_iso_t_separator(self):
        self.add_session("tsep")
        self.add_message("tsep", "T 分隔素材", self.at(9, 45))
        result = self.run_script("--source", "opencode",
                                 "--since", "2026-08-07T09:30",
                                 "--until", "2026-08-07T10:30")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("T 分隔素材", result.stdout)

    def test_date_and_since_are_mutually_exclusive(self):
        result = self.run_script("--source", "opencode",
                                 "--date", "2026-08-07", "--since", "2026-08-07")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("互斥", result.stderr)

    def test_until_without_since_errors(self):
        result = self.run_script("--source", "opencode", "--until", "2026-08-08")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--until", result.stderr)

    def test_start_after_end_errors(self):
        result = self.run_script("--source", "opencode",
                                 "--since", "2026-08-08", "--until", "2026-08-07")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("时间范围无效", result.stderr)

    def test_cross_day_outputs_mm_dd_hhmm(self):
        self.add_session("cross")
        for seq, (when, text) in enumerate((
            (self.at(9, 0), "首日素材"), (self.at(9, 0, day=1), "次日素材"),
        )):
            self.add_message("cross", text, when, seq)
        self.db.execute("update session_v2 set time_created=?, time_updated=? where id=?",
                        (self.start - 86400000, self.end + 86400000, "cross"))
        result = self.run_script("--source", "opencode", "--all-dirs",
                                 "--since", "2026-08-07", "--until", "2026-08-08")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("# sessions · 2026-08-07 00:00 → 2026-08-09 00:00", result.stdout)
        self.assertIn("[08-07 09:00]", result.stdout)
        self.assertIn("[08-08 09:00]", result.stdout)
        self.assertIn("首日素材", result.stdout)
        self.assertIn("次日素材", result.stdout)


if __name__ == "__main__":
    unittest.main()
