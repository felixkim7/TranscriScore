// PreToolUse hook: stops Claude from changing things that only a person should change.
//
//   node guard.mjs files   the reference scores, the clip list and the saved baseline; for subagents
//                          also the scorer (the user lets the main session fix that itself)
//   node guard.mjs git     anything that changes git history, branches or pull requests
//   node guard.mjs check   self-test
//
// "files" asks the user, or refuses when the call comes from a subagent. "git" always refuses.
//
// ponytail: matches command text, so it catches slips, not a determined bypass (a script that
// builds the path itself gets through). `git status backend/eval` after an experiment is the backstop.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ANSWERS = String.raw`(?:eval[\\/](?:reference\b|(?:clips\.json|baseline\.json)(?![\w.]))|clips[\\/][\w*]+[\\/]reference\.json)`;
const ANSWERS_AND_SCORER = String.raw`(?:${ANSWERS}|eval[\\/]score\.py(?![\w.]))`;
const shellWrites = (PROTECTED) => [
  String.raw`>\s*["']?[^\s"'|;&<>]*${PROTECTED}`,
  String.raw`\b(?:rm|mv|tee|truncate|del|sed\s+-i\S*|Remove-Item|Move-Item|Rename-Item|Set-Content|Add-Content|Clear-Content|Out-File)\b[^|;&\n]*${PROTECTED}`,
  String.raw`\b(?:cp|Copy-Item)\b[^|;&\n]*\s["']?[^\s"'|;&]*${PROTECTED}[^\s|;&]*\s*(?:$|[|;&\n])`,
  String.raw`--save[\s=]+["']?[^\s"']*${PROTECTED}`,
].map((p) => new RegExp(p, "i"));
const scriptWrites = /write_text|write_bytes|writeFile|open\([^)]*["'][wax]b?\+?["']/;

// A git or gh command at the start of a line or after ; & | ( and any VAR=x or global options.
const START = String.raw`(?:^|[\n;&|(]|\$\()\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:&\s*)?(?:"(?:[^"\n]*[\\/])?|'(?:[^'\n]*[\\/])?|(?:[^\s"';&|]*[\\/])?)`;
const gitCommand = new RegExp(START + String.raw`git(?:\.exe)?["']?((?:\s+(?:-[cC]\s+(?:"[^"]*"|'[^']*'|\S+)|--?[\w-]+(?:=\S+)?))*)\s+([a-z-]+)([^\n;&|)]*)`, "g");
const ghCommand = new RegExp(START + String.raw`gh(?:\.exe)?["']?\s+(?:(?:pr|issue|release|repo|run|workflow)\s+(?:create|merge|close|reopen|edit|comment|review|ready|delete|sync|rename|fork|run|cancel)|api\b[^\n;&|]*\s(?:-X|--method|-f|-F|--field|--raw-field|--input)\b)`);
const gitWrites = new Set(
  "add am apply bisect checkout cherry-pick clean commit gc init merge mv prune pull push rebase reset restore revert rm switch update-ref".split(" "),
);
const listingOnly = {
  branch: /^(?:\s+(?:-[avrl]+|--(?:show-current|all|remotes|verbose|list|merged|no-merged|contains|sort|format)(?:=\S+)?))*\s*$/,
  tag: /^(?:\s+(?:-l|--list|-n\d*)\b.*)?\s*$/,
  stash: /^\s+(?:list|show)\b/,
  worktree: /^\s+list\b/,
  remote: /^(?:\s+(?:-v|show\b.*|get-url\b.*))?\s*$/,
};

function changesGit(command) {
  for (const [, , verb, rest] of command.matchAll(gitCommand)) {
    if (gitWrites.has(verb)) return `git ${verb}`;
    if (verb in listingOnly && !listingOnly[verb].test(rest.replace(/\s*\d?>.*$/, ""))) return `git ${verb}${rest}`;
  }
  return ghCommand.test(command) ? "gh" : null;
}

export function judge(mode, { tool_name: tool, tool_input: input = {}, agent_id: agent }) {
  const command = input.command ?? "";
  if (mode === "git") {
    const what = tool === "EnterWorktree" || input.isolation === "worktree" ? "a git worktree" : changesGit(command);
    return what && ["deny", `Blocked ${what}: the user does every branch, commit, push and merge personally. Leave the change uncommitted and tell them the command to run.`];
  }
  const path = input.file_path ?? input.notebook_path ?? "";
  const PROTECTED = agent ? ANSWERS_AND_SCORER : ANSWERS;
  const named = new RegExp(PROTECTED, "i");
  const hit = named.test(path) || shellWrites(PROTECTED).some((p) => p.test(command)) || (named.test(command) && scriptWrites.test(command));
  return hit && [
    agent ? "deny" : "ask",
    "This changes a reference score, the clip list, the saved baseline or (for a subagent) the scorer, which decide whether an experiment passed. Only change them when the user asked for it. If the scorer looks wrong, report that instead.",
  ];
}

function check() {
  const shell = (mode, command, extra) => (judge(mode, { tool_name: "Bash", tool_input: { command }, ...extra }) || [null])[0];
  const edit = (file_path, extra) => (judge("files", { tool_name: "Edit", tool_input: { file_path }, ...extra }) || [null])[0];
  for (const c of [
    "git commit -m x", "cd repo && git push", "git -C \"a b\" commit -m x", "git -c user.name=x commit", "GIT_DIR=x git merge main",
    "git branch new-one", "git branch -D old", "git switch -c x", "git checkout main", "git stash", "git tag v1", "git worktree add ../x",
    "echo hi; git add .", "git status\ngit reset --hard", "\"C:/Program Files/Git/bin/git.exe\" commit -m x", "gh pr create --fill", "gh api repos/a/b -X POST",
  ]) assert.equal(shell("git", c), "deny", c);
  for (const c of [
    "git status -sb", "git diff --stat", "git log --oneline -3", "git branch -avv", "git branch --show-current 2>/dev/null", "git show HEAD:a.py > b.py",
    "git stash list", "git worktree list", "git remote -v", "git tag", "git clone https://x/y z", "git check-ignore -v x", "git ls-files | grep add",
    "grep -rn 'git commit' docs", "echo git push", "gh pr view 3", "gh api repos/a/b", "ls digit commit",
  ]) assert.equal(shell("git", c), null, c);
  assert.equal(judge("git", { tool_name: "Agent", tool_input: { isolation: "worktree" } })[0], "deny");
  assert.equal(judge("git", { tool_name: "Agent", tool_input: { prompt: "x" } }), null);

  for (const f of ["C:\\r\\backend\\eval\\clips.json", "/r/backend/eval/reference/sample2.musicxml", "backend/eval/baseline.json", "s/datasets/clips/bach_862/reference.json"]) {
    assert.equal(edit(f), "ask", f);
    assert.equal(edit(f, { agent_id: "a1" }), "deny", f);
  }
  for (const f of ["backend/eval/prepare_data.py", "docs/experiments/x.md", "backend/eval/score.pyx", "backend/app/services/score.py"]) assert.equal(edit(f), null, f);
  for (const c of [
    "echo {} > backend/eval/baseline.json", "rm -rf backend/eval/reference", "cp new.json eval/baseline.json", "cp x eval/reference/",
    "python eval/score.py --save eval/baseline.json", "Set-Content -Path backend\\eval\\clips.json -Value x",
  ]) assert.equal(shell("files", c), "ask", c);
  assert.equal(edit("C:\\r\\backend\\eval\\score.py"), null);
  assert.equal(edit("C:\\r\\backend\\eval\\score.py", { agent_id: "a1" }), "deny");
  for (const c of ["sed -i 's/a/b/' eval/score.py", "python -c \"open('eval/score.py','w')\""]) {
    assert.equal(shell("files", c), null, c);
    assert.equal(shell("files", c, { agent_id: "a1" }), "deny", c);
  }
  for (const c of [
    "python eval/score.py --pred out --compare eval/baseline.json", "python eval/score.py --compare eval/baseline.json > log.txt 2>&1", "cat eval/score.py",
    "cp eval/baseline.json /tmp/old.json", "python eval/score.py --save out/transkun.json --compare eval/baseline.json", "rm out.txt; cat eval/clips.json",
  ]) assert.equal(shell("files", c), null, c);
  console.log("check passed");
}

const mode = process.argv[2];
if (mode === "check") check();
else {
  const verdict = judge(mode, JSON.parse(readFileSync(0, "utf8")));
  if (verdict) {
    const [permissionDecision, permissionDecisionReason] = verdict;
    console.log(JSON.stringify({ hookSpecificOutput: { hookEventName: "PreToolUse", permissionDecision, permissionDecisionReason } }));
  }
}
