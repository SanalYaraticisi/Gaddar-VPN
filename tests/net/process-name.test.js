'use strict';

/* Whether the Gaddar that wrote a state file still runs (boot.js
 * processName / listsProgram, used by app-env.js and system-proxy.js). The
 * Tauri build's Node part runs as gaddar-node[.exe] while process.execPath
 * is the app's own program: recorded under that name, a running Gaddar was
 * taken for gone and the restore after a power cut took its live proxy
 * settings away. */

const fs = require('fs');
const path = require('path');
const { ROOT, suite } = require('./helpers');

const Boot = require(path.join(ROOT, 'electron', 'boot.js'));
const t = suite('process-name');

const tasklist = (image, pid = 4242) => `"${image}","${pid}","Console","1","81,234 K"\r\n`;

Boot.setProcessName(null);
t.ok(Boot.processName() === path.basename(process.execPath), 'Electron: the program itself, as before');
Boot.setProcessName(path.join(ROOT, 'resources', 'node', 'gaddar-node.exe'));
t.ok(Boot.processName() === 'gaddar-node.exe', 'Tauri: the Node part\'s own name, not the app\'s');
Boot.setProcessName(null);

t.ok(Boot.listsProgram(tasklist('gaddar-node.exe'), 'gaddar-node.exe'), 'recorded by this version: the running Node part is found');
t.ok(Boot.listsProgram(tasklist('gaddar-node.exe'), 'Gaddar.exe') && Boot.listsProgram('gaddar-node\n', 'Gaddar'),
  'recorded by an earlier Tauri build (the app\'s name for the Node part\'s process): still found running');
t.ok(Boot.listsProgram(tasklist('Gaddar.exe'), 'Gaddar.exe'), 'Electron builds: their own name, as before');
t.ok(!Boot.listsProgram(tasklist('notepad.exe'), 'Gaddar.exe') && !Boot.listsProgram(tasklist('notepad.exe'), 'gaddar-node.exe') && !Boot.listsProgram('sleep\n', 'Gaddar'),
  'another program under a reused process id: not Gaddar');
t.ok(!Boot.listsProgram(tasklist('gaddar-node.exe'), 'Other.exe'), 'only Gaddar\'s own names count for its Node part');
t.ok(Boot.listsProgram('anything', '') && Boot.listsProgram('anything', undefined), 'no name recorded: taken to be running, as before');
t.ok(Boot.listsProgram('gaddar-node-l\n', 'gaddar-node-long-name'), 'ps shows 15 characters on Linux: compared on those');

// The writers record it, and host.js keeps the name before process.execPath changes.
const read = (...p) => fs.readFileSync(path.join(ROOT, ...p), 'utf8');
const host = read('electron', 'host.js');
t.ok(/const ownExe = process\.execPath;\s*(?:\/\/[^\n]*\n\s*)*if \(process\.env\.GADDAR_EXEC\) process\.execPath = process\.env\.GADDAR_EXEC;[\s\S]*require\(from\('boot\.js'\)\)\.setProcessName\(ownExe\);[\s\S]*require\(from\('main\.js'\)\);/.test(host)
  && (host.match(/ownExe\s*=/g) || []).length === 1,
  'host.js keeps the Node part\'s name before it gives process.execPath the app\'s');
t.ok(/exe: Boot\.processName\(\)/.test(read('electron', 'app-env.js')) && /exe: Boot\.processName\(\)/.test(read('electron', 'system-proxy.js'))
  && !/exe: path\.basename\(process\.execPath\)/.test(read('electron', 'app-env.js') + read('electron', 'system-proxy.js')),
'the state files record that name');
t.ok(/return Boot\.listsProgram\(out, exe\);/.test(read('electron', 'app-env.js')) && /return Boot\.listsProgram\(out, owner\.exe\);/.test(read('electron', 'system-proxy.js')),
  'and both checks read it the same way');

console.log(`process-name: ${t.count} passed`);
process.exit(0);
