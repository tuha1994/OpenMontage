import { loadProject } from './project.js';
const el = id => document.getElementById(id);
const video = el('video');
let project, index = -1, mediaUrl, generation = 0;
const seconds = n => n.toFixed(1) + ' s';

function button(parent, type, title, detail, action) {
  const item = document.createElement('button');
  item.className = type;
  item.textContent = title;
  const sub = document.createElement('span');
  sub.textContent = detail;
  item.append(sub);
  item.addEventListener('click', action);
  parent.append(item);
  return item;
}

function clearVideo() {
  video.onloadedmetadata = null;
  video.pause();
  video.removeAttribute('src');
  video.load();
  if (mediaUrl) URL.revokeObjectURL(mediaUrl);
  mediaUrl = null;
  video.hidden = true;
  el('placeholder').hidden = false;
}

function select(next, autoplay = false) {
  index = next;
  clearVideo();
  const clip = project.clips[index];
  [...el('clips').children].forEach((node, i) => node.setAttribute('aria-current', i === next));
  [...el('scenes').children].forEach((node, i) => node.setAttribute('aria-current', project.scenes[i].id === clip?.scene));
  el('shot').textContent = clip?.shot || 'Canvas';
  el('take').textContent = clip?.asset?.id || '';
  const file = project.entries.get(clip?.path);
  if (!clip || !clip.asset || !file) {
    el('placeholder').textContent = !clip ? 'Chưa có shot' : !clip.asset ? 'Chưa xác nhận được take đã duyệt' : 'Thiếu tệp ' + clip.path;
    return;
  }
  mediaUrl = URL.createObjectURL(file);
  el('placeholder').hidden = true;
  video.hidden = false;
  video.onloadedmetadata = () => {
    video.currentTime = clip.from;
    video.playbackRate = clip.speed;
    if (autoplay) video.play().catch(() => {});
  };
  video.src = mediaUrl;
}
function advance() {
  if (index + 1 < project.clips.length) select(index + 1, true);
  else video.pause();
}
video.addEventListener('ended', () => { if (project && video.currentSrc === mediaUrl) advance(); });
video.addEventListener('timeupdate', () => {
  if (!video.paused && video.currentSrc === mediaUrl && video.currentTime >= project.clips[index].to) advance();
});
video.addEventListener('play', () => {
  const clip = project?.clips[index];
  if (clip && (video.currentTime < clip.from || video.currentTime >= clip.to)) video.currentTime = clip.from;
});

el('folder').addEventListener('change', async event => {
  const ticket = ++generation;
  const files = [...event.target.files];
  event.target.value = '';
  if (!files.length) return;
  try {
    const loaded = await loadProject(files);
    if (generation !== ticket) return;
    project = loaded;
    el('title').textContent = project.title;
    el('status').textContent = project.scenes.length + ' cảnh · ' + project.clips.length + ' đoạn dựng';
    el('duration').textContent = seconds(project.duration);
    el('scenes').replaceChildren();
    el('clips').replaceChildren();
    project.scenes.forEach(scene => {
      const first = project.clips.findIndex(clip => clip.scene === scene.id);
      button(el('scenes'), 'scene', scene.id, scene.description || scene.text, () => select(first)).disabled = first < 0;
    });
    project.clips.forEach((clip, i) => {
      const item = button(el('clips'), 'clip', clip.shot, seconds(clip.start) + ' – ' + seconds(clip.end), () => select(i));
      item.style.flexGrow = clip.end - clip.start;
    });
    select(project.clips.length ? 0 : -1);
  } catch (error) {
    if (generation === ticket) el('status').textContent = 'Không mở được dự án. ' + error.message;
  }
});
