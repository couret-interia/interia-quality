import ast
import contextlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from interia_quality import cli, engine
from interia_quality.doctor import latex_doctor
from interia_quality.refactor import apply, ai_apply


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.previous = Path.cwd()
        self.temporary = tempfile.TemporaryDirectory()
        os.chdir(self.temporary.name)

    def tearDown(self):
        os.chdir(self.previous)
        self.temporary.cleanup()

    def try_symlink(self, path, target):
        try:
            path.symlink_to(target)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                return False
            raise
        return True

    def test_quality_exit_follows_report(self):
        for ok, status in [(True, 0), (False, 1)]:
            with patch.object(engine, 'run_all', return_value={'example': {'ok': ok}}):
                self.assertEqual(cli.run_command('check', []), status)
                self.assertEqual(json.loads(Path('quality_report.json').read_text())['example']['ok'], ok)

    def test_quality_report_publication_preserves_previous_report_on_failure(self):
        destination = Path('quality_report.json')
        original = b'{"previous": true}'
        destination.write_bytes(original)
        if os.name == 'posix':
            destination.chmod(0o640)
        real_replace = os.replace

        def verify_before_rename(temporary, final):
            self.assertEqual(Path(final).read_bytes(), original)
            self.assertEqual(json.loads(Path(temporary).read_text()), {'current': True})
            raise OSError('simulated replacement failure')

        with patch('interia_quality.reports.os.replace', side_effect=verify_before_rename):
            with self.assertRaisesRegex(OSError, 'simulated replacement failure'):
                engine.save_report({'current': True})
        self.assertEqual(destination.read_bytes(), original)
        self.assertEqual(list(Path('.').iterdir()), [destination])

        with patch('interia_quality.reports.os.replace', wraps=real_replace) as publish:
            engine.save_report({'current': True})
        publish.assert_called_once()
        self.assertEqual(json.loads(destination.read_text()), {'current': True})
        if os.name == 'posix':
            self.assertEqual(destination.stat().st_mode & 0o777, 0o640)

    def test_board_install_and_force(self):
        self.assertEqual(cli.run_command('init-board', []), 0)
        board = Path('interia_quality/board/interia_portal.html')
        content = board.read_bytes()
        board.write_text('changed')
        self.assertEqual(cli.run_command('init-board', []), 1)
        self.assertEqual(board.read_text(), 'changed')
        self.assertEqual(cli.run_command('init-board', ['--force']), 0)
        self.assertEqual(board.read_bytes(), content)

    def test_cli_with_redirected_legacy_encoding(self):
        package_root = str(Path(cli.__file__).resolve().parents[1])
        env = dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONPATH=package_root)
        result = subprocess.run([sys.executable, '-m', 'interia_quality.cli', 'init-board'],
                                env=env, encoding='cp1252', capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Board copied', result.stdout)
        self.assertTrue(Path('interia_quality/board/interia_portal.html').is_file())

    def test_board_copy_failure_preserves_existing_board(self):
        board = Path('interia_quality/board')
        board.mkdir(parents=True)
        previous = board / 'user-customization.html'
        previous.write_bytes(b'keep my board')
        with patch.object(Path, 'read_bytes', side_effect=OSError('source read failed')):
            self.assertEqual(cli.run_command('init-board', ['--force']), 1)
        self.assertEqual(previous.read_bytes(), b'keep my board')
        self.assertEqual(list(board.iterdir()), [previous])

    def test_board_publication_failure_restores_existing_board(self):
        board = Path('interia_quality/board')
        board.mkdir(parents=True)
        previous = board / 'user-customization.html'
        previous.write_bytes(b'keep my board')
        real_replace = os.replace

        def fail_publication(source, destination):
            if Path(source).name == 'prepared':
                raise OSError('publication failed')
            return real_replace(source, destination)

        with patch('interia_quality.cli.os.replace', side_effect=fail_publication):
            self.assertEqual(cli.run_command('init-board', ['--force']), 1)
        self.assertEqual(previous.read_bytes(), b'keep my board')
        self.assertEqual(list(board.parent.iterdir()), [board])

    def test_board_failed_restoration_keeps_recovery_copy(self):
        board = Path('interia_quality/board')
        board.mkdir(parents=True)
        (board / 'user-customization.html').write_bytes(b'keep my board')
        real_replace = os.replace

        def fail_publication_and_restoration(source, destination):
            if Path(source).name in ('prepared', 'previous'):
                raise OSError('rename failed')
            return real_replace(source, destination)

        with patch('interia_quality.cli.os.replace', side_effect=fail_publication_and_restoration):
            self.assertEqual(cli.run_command('init-board', ['--force']), 1)
        recovery = list(board.parent.glob('.interia-board-*/previous/user-customization.html'))
        self.assertEqual(len(recovery), 1)
        self.assertEqual(recovery[0].read_bytes(), b'keep my board')

    def test_latex_doctor_checks_labels_and_unused_macro_names(self):
        path = Path('paper.tex')
        path.write_text('\n'.join([
            r'\section{Introduction}',
            r'\begin{figure}',
            r'\end{figure}',
            r'\newcommand{\result}{value}',
            r'\newcommand{\resultSummary}{summary}',
            r'\resultSummary',
        ]), encoding='utf-8')
        issues = latex_doctor.scan_tex_file(path)
        self.assertEqual(
            [(issue['type'], issue['line']) for issue in issues],
            [('section_without_label', 1), ('environment_without_label', 2),
             ('unused_macro', None)],
        )
        self.assertIn(r'\result ', issues[-1]['message'])

        path.write_text('\n'.join([
            r'\section{Results}\label{sec:results}',
            r'\begin{figure}',
            r'\label{fig:results}',
            r'\end{figure}',
        ]), encoding='utf-8')
        self.assertEqual(latex_doctor.scan_tex_file(path), [])

    def test_docstrings_multiline_async_nested_and_inline(self):
        src = ('def f(\n    value: int,\n):\n    return value\n\n'
               'async def g():\n    return 2\n\n'
               'def h(): return 3\n\n'
               'def outer():\n    @staticmethod\n    def inner():\n        return 4\n    return inner()\n')
        path = Path('code.py'); path.write_text(src)
        functions = [n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        plan = {'python': [{'type':'missing_docstring', 'file':str(path), 'lines':[n.lineno,n.end_lineno], 'function':n.name} for n in functions]}
        apply.apply_docstring_suggestions(plan)
        text = path.read_text(); compile(text, str(path), 'exec')
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.assertIsNotNone(ast.get_docstring(node))
        self.assertEqual(Path('code.py.interia-refactor-backup').read_text(), src)

    def edit(self, file='code.py', new='value = 2'):
        return {'file':file, 'location':{'start_line':1,'end_line':1}, 'old_snippet':'value = 1', 'new_snippet':new}

    def test_docstring_preserves_physical_lines_and_missing_final_newline(self):
        for ending in (b'\r\n', b'\n', b'\r'):
            with self.subTest(ending=ending):
                path = Path('physical.py')
                original = ending.join([b'# page\x0cbreak', b'def f():', b'    return 7'])
                path.write_bytes(original)
                plan = {'python': [{'type': 'missing_docstring', 'file': path.name,
                                    'lines': [2, 3], 'function': 'f'}]}
                apply.apply_docstring_suggestions(plan)
                self.assertEqual(path.read_bytes(), original.replace(
                    b'    return', b'    """TODO: add docstring."""' + ending + b'    return'))
                backup = Path(path.name + '.interia-refactor-backup')
                self.assertEqual(backup.read_bytes(), original)
                backup.unlink()

    def test_ai_validation_before_any_write_and_backup_preserved(self):
        path = Path('code.py'); path.write_text('value = 1\n')
        for name in ['../escape.py', str(path.resolve()), '.git/config']:
            with self.assertRaises(ValueError):
                ai_apply.apply_all_edits({'edits':[self.edit(), self.edit(name)]})
            self.assertEqual(path.read_text(), 'value = 1\n')
        with self.assertRaises(SyntaxError):
            ai_apply.apply_all_edits({'edits':[self.edit(new='def broken(')]})
        self.assertFalse(Path('code.py.interia-ai-backup').exists())
        ai_apply.apply_all_edits({'edits':[self.edit()]})
        self.assertEqual(path.read_text(), 'value = 2\n')
        backup = Path('code.py.interia-ai-backup')
        self.assertEqual(backup.read_text(), 'value = 1\n')
        edit = self.edit(new='value = 3'); edit['old_snippet']='value = 2'
        ai_apply.apply_all_edits({'edits':[edit]})
        self.assertEqual(backup.read_text(), 'value = 1\n')

    def test_symlinks_stale_and_overlapping_edits_rejected(self):
        Path('code.py').write_text('value = 1\n')
        with self.subTest(case='symlink'):
            if not self.try_symlink(Path('link.py'), 'code.py'):
                self.skipTest('Runner cannot create symlinks')
            with self.assertRaises(ValueError):
                ai_apply.apply_all_edits({'edits': [self.edit('link.py')]})
            backup = Path('code.py.interia-ai-backup')
            self.assertTrue(self.try_symlink(backup, 'code.py'))
            with self.assertRaises(ValueError):
                ai_apply.apply_all_edits({'edits': [self.edit()]})
            backup.unlink()
        with self.assertRaises(ValueError):
            ai_apply.apply_all_edits({'edits': [self.edit(), self.edit()]})
        stale=self.edit(); stale['old_snippet']='other = 1'
        with self.assertRaises(ValueError): ai_apply.apply_all_edits({'edits':[stale]})
        self.assertEqual(Path('code.py').read_text(), 'value = 1\n')

    def test_plan_and_apply_round_trip(self):
        from interia_quality.refactor import plan
        Path('roundtrip.py').write_text('def f(\n    value,\n):\n    return value\n')
        self.assertEqual(plan.main(), 0)
        self.assertEqual(apply.main(), 0)
        self.assertEqual(ast.get_docstring(ast.parse(Path('roundtrip.py').read_text()).body[0]), 'TODO: add docstring.')

    def test_invalid_second_file_prevents_first_write(self):
        Path('code.py').write_text('value = 1\n')
        Path('second.py').write_text('value = 1\n')
        with self.assertRaises(SyntaxError):
            ai_apply.apply_all_edits({'edits':[self.edit(), self.edit('second.py', 'def broken(')]})
        self.assertEqual(Path('code.py').read_text(), 'value = 1\n')
        self.assertFalse(Path('code.py.interia-ai-backup').exists())

    def test_backup_failure_prevents_replacement_and_preserves_crlf(self):
        original = b'value = 1\r\n'
        Path('code.py').write_bytes(original)
        edit = self.edit(); edit['old_snippet'] = 'value = 1\r\n'
        with patch('interia_quality.refactor.safe_files.os.fsync', side_effect=OSError('disk error')):
            with self.assertRaises(OSError): ai_apply.apply_all_edits({'edits':[edit]})
        self.assertEqual(Path('code.py').read_bytes(), original)
        self.assertFalse(Path('code.py.interia-ai-backup').exists())
        self.assertEqual(list(Path('.').iterdir()), [Path('code.py')])
        ai_apply.apply_all_edits({'edits':[edit]})
        self.assertEqual(Path('code.py.interia-ai-backup').read_bytes(), original)

    def test_invalid_line_numbers_never_edit_files(self):
        path = Path('code.py'); path.write_text('value = 1\n')
        locations = ['lines 1-1', None, {},
                     {'start_line': 1, 'end_line': 0},
                     {'start_line': True, 'end_line': 1},
                     {'start_line': 1.9, 'end_line': 1},
                     {'start_line': '1', 'end_line': '1'}]
        for location in locations:
            with self.subTest(location=location):
                edit = self.edit(); edit['location'] = location
                with self.assertRaises(ValueError):
                    ai_apply.apply_all_edits({'edits':[edit]})
                self.assertEqual(path.read_text(), 'value = 1\n')
                self.assertFalse(Path('code.py.interia-ai-backup').exists())

    def test_backup_publication_failure_never_replaces_source(self):
        path = Path('code.py'); path.write_text('value = 1\n')
        with patch('interia_quality.refactor.safe_files.os.link', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                ai_apply.apply_all_edits({'edits':[self.edit()]})
        self.assertEqual(path.read_text(), 'value = 1\n')
        self.assertEqual(list(Path('.').iterdir()), [path])

    def test_edit_refuses_changes_during_staging(self):
        path = Path('code.py')
        original = b'value = 1\n'
        concurrent = b'value = 99\n'
        path.write_bytes(original)
        real_fsync = os.fsync
        calls = 0

        def mutate_after_staging(fd):
            nonlocal calls
            real_fsync(fd)
            calls += 1
            if calls == 2:
                path.write_bytes(concurrent)

        with patch('interia_quality.refactor.safe_files.os.fsync', side_effect=mutate_after_staging):
            with self.assertRaisesRegex(ValueError, 'changed during preparation'):
                ai_apply.apply_all_edits({'edits': [self.edit()]})
        self.assertEqual(path.read_bytes(), concurrent)
        backup = Path('code.py.interia-ai-backup')
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(set(Path('.').iterdir()), {path, backup})

    def test_edit_rechecks_symlink_after_staging(self):
        path = Path('code.py')
        path.write_text('value = 1\n')
        other = Path('other.py')
        other.write_text('value = 99\n')
        probe = Path('symlink-probe')
        if not self.try_symlink(probe, other):
            self.skipTest('Runner cannot create symlinks')
        probe.unlink()
        real_fsync = os.fsync
        calls = 0

        def substitute_symlink(fd):
            nonlocal calls
            real_fsync(fd)
            calls += 1
            if calls == 2:
                path.unlink()
                path.symlink_to(other)

        with patch('interia_quality.refactor.safe_files.os.fsync', side_effect=substitute_symlink):
            with self.assertRaisesRegex(ValueError, 'Symlink'):
                ai_apply.apply_all_edits({'edits': [self.edit()]})
        self.assertTrue(path.is_symlink())
        self.assertEqual(other.read_text(), 'value = 99\n')
        self.assertEqual(set(Path('.').iterdir()), {path, other, Path('code.py.interia-ai-backup')})

    def test_unknown_options_never_dispatch_mutating_commands(self):
        for command, function in [('ai-apply', '_run_ai_apply'),
                                  ('refactor-apply', '_run_refactor_apply'),
                                  ('init-board', '_copy_board_tree')]:
            with self.subTest(command=command), patch.object(cli, function) as run:
                self.assertEqual(cli.run_command(command, ['--dry-run']), 1)
                run.assert_not_called()

    def test_ai_edits_use_physical_lines_and_preserve_terminators(self):
        for ending in ('\n', '\r\n', '\r'):
            with self.subTest(ending=repr(ending)):
                path = Path('physical.py')
                original = '# page\fbreak' + ending + 'value = 1' + ending
                path.write_bytes(original.encode())
                edit = self.edit(path.name)
                edit['location'] = {'start_line': 2, 'end_line': 2}
                ai_apply.apply_all_edits({'edits': [edit]})
                self.assertEqual(path.read_bytes(), original.replace('value = 1', 'value = 2').encode())
                Path(path.name + '.interia-ai-backup').unlink()

    def test_portal_is_read_only_and_confined(self):
        Path('private.txt').write_text('secret')
        Path('quality_report.json').write_text('{}')
        linked = self.try_symlink(Path('ai_response.json'), 'private.txt')
        server=cli._start_portal_server(0)
        thread=threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            def request(path, method='GET', headers=None):
                client=http.client.HTTPConnection(*server.server_address)
                client.request(method,path,headers=headers or {})
                response=client.getresponse(); result=(response.status,dict(response.getheaders()),response.read())
                client.close(); return result
            self.assertEqual(request('/quality_report.json')[0],200)
            self.assertEqual(request('/interia_quality/board/ai_preview.html')[0],200)
            for path in ['/private.txt','/.git/config','/','/%2e%2e/private.txt','/webcli.html']:
                self.assertEqual(request(path)[0],404)
            with patch.object(cli, 'run_command') as run:
                self.assertEqual(request('/?run=ai-apply')[0],405)
                self.assertEqual(request('/',method='POST')[0],405)
                run.assert_not_called()
            self.assertEqual(request('/quality_report.json',headers={'Host':'evil.test'})[0],403)
            self.assertEqual(request('/quality_report.json',headers={'Origin':'https://evil.test'})[0],403)
            self.assertNotIn('Access-Control-Allow-Origin',request('/quality_report.json')[1])
            with self.subTest(case='symlink'):
                if not linked:
                    self.skipTest('Runner cannot create symlinks')
                self.assertEqual(request('/ai_response.json')[0], 404)
        finally:
            server.shutdown(); server.server_close(); thread.join()


if __name__ == '__main__':
    unittest.main()
