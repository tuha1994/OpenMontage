const names = ['script', 'scene_plan', 'asset_manifest', 'decision_log', 'edit_decisions'];
function pathKey(path) {
  return String(path || '').replaceAll('\\', '/').replace(/^\.\//, '');
}

export async function loadProject(files) {
  const entries = new Map();
  for (const file of files) {
    const parts = file.webkitRelativePath.split('/');
    entries.set(parts.slice(1).join('/'), file);
  }
  const read = async (path) => JSON.parse(await entries.get(path).text());
  const data = {};
  for (const name of names) {
    const path = 'artifacts/' + name + '.json';
    if (entries.has(path)) data[name] = await read(path);
  }
  if (!data.decision_log && entries.has('decision_log.json')) data.decision_log = await read('decision_log.json');
  for (const path of [...entries.keys()].filter(key => /^checkpoint_[^/]+\.json$/.test(key)).sort()) {
    if (names.every(name => data[name])) break;
    const checkpoint = await read(path);
    for (const name of names) {
      const value = checkpoint.artifacts?.[name];
      if (data[name] || !value) continue;
      if (typeof value === 'object') data[name] = value;
      else if (entries.has(pathKey(value))) data[name] = await read(pathKey(value));
    }
  }
  if (!data.scene_plan || !data.edit_decisions) throw new Error('Thiếu scene_plan hoặc edit_decisions trong dự án.');
  return { ...makeBoard(data), entries };
}

export function makeBoard(data) {
  const assets = data.asset_manifest?.assets || [];
  const decisions = data.decision_log?.decisions || [];
  const scenes = data.scene_plan.scenes.map(scene => ({
    ...scene, text: data.script?.sections?.find(s => s.id === (scene.script_section_id || scene.id))?.text || ''
  }));
  let duration = 0;
  const clips = data.edit_decisions.cuts.map(cut => {
    const meta = data.edit_decisions.metadata?.timeline?.find(row => row.cut_id === cut.id);
    const shot = meta?.shot_id || cut.id;
    const source = pathKey(cut.source);
    const decision = decisions.findLast(d => scenes.some(scene =>
      d.subject === 'Approved take for ' + scene.id + '/' + shot &&
      (!meta || meta.scene_id === scene.id)));
    const asset = assets.find(a => a.id === decision?.selected &&
      decision.user_approved === true && decision.subject === 'Approved take for ' + a.scene_id + '/' + shot &&
      (!meta || meta.take_id === a.id) &&
      (cut.source === a.id || source === pathKey(a.path) || source.endsWith('/' + pathKey(a.path))));
    const speed = cut.speed ?? 1;
    if (![cut.in_seconds, cut.out_seconds, speed].every(Number.isFinite) ||
        cut.in_seconds < 0 || cut.out_seconds <= cut.in_seconds || speed <= 0) throw new Error('Điểm cắt không hợp lệ ở ' + cut.id);
    const start = duration;
    duration += (cut.out_seconds - cut.in_seconds) / speed;
    return { id: cut.id, shot, scene: asset?.scene_id || meta?.scene_id, asset,
      path: pathKey(asset?.path), start, end: duration, from: cut.in_seconds, to: cut.out_seconds, speed };
  });
  return { title: data.script?.title || 'Dự án phim', scenes, clips, duration };
}
