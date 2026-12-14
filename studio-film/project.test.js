import { describe, expect, it } from 'vitest';
import { loadProject, makeBoard } from './project.js';

const decisions = [{subject:'Approved take for A/shot1', selected:'take2', user_approved:true}];
function fixture() {
  return {script:{title:'Phim',sections:[{id:'A',text:'Cảnh mở'}]},
    scene_plan:{scenes:[{id:'A'}]}, asset_manifest:{assets:[
      {id:'take1',scene_id:'A',path:'old.mp4'},{id:'take2',scene_id:'A',path:'clips/new.mp4'}]},
    decision_log:{decisions:[...decisions]}, edit_decisions:{
      cuts:[{id:'shot1', source:'D:/project/clips/new.mp4',in_seconds:1,out_seconds:9,speed:2}]}};
}
const file = (name, body) => ({webkitRelativePath:'film/' + name,text:async () => JSON.stringify(body)});
describe('Backlot project', () => {
  it('joins the approved revision and applies source trim and speed', () => {
    const board = makeBoard(fixture());
    expect(board.duration).toBe(4);
    expect(board.scenes[0].text).toBe('Cảnh mở');
    expect(board.clips[0]).toMatchObject({scene:'A',path:'clips/new.mp4',from:1,to:9,start:0,end:4});
  });
  it('preserves cut identity when multiple intervals use a shot', () => {
    const data = fixture();
    data.edit_decisions.cuts[0].id = 'cut-1';
    data.edit_decisions.metadata = {timeline:[{cut_id:'cut-1',scene_id:'A',shot_id:'shot1',take_id:'take2'}]};
    expect(makeBoard(data).clips[0].asset.id).toBe('take2');
  });
  it('does not use a revoked decision or mismatched source', () => {
    const data = fixture();
    data.decision_log.decisions.push({...decisions[0],user_approved:false});
    expect(makeBoard(data).clips[0].asset).toBeUndefined();
    data.decision_log.decisions.pop();
    data.edit_decisions.cuts[0].source = 'old.mp4';
    expect(makeBoard(data).clips[0].asset).toBeUndefined();
  });
  it('reads canonical artifacts before inline and referenced checkpoints', async () => {
    const data = fixture();
    const result = await loadProject([file('checkpoint_edit.json',{artifacts:{...data,script:'script-old.json',scene_plan:'scenes.json'}}),
      file('scenes.json',data.scene_plan), file('artifacts/script.json',data.script)]);
    expect(result.title).toBe('Phim');
    expect(result.clips[0].asset.id).toBe('take2');
  });
  it('reports invalid cuts and missing project artifacts', async () => {
    const data = fixture();
    data.edit_decisions.cuts[0].speed = 0;
    expect(() => makeBoard(data)).toThrow(/shot1/);
    await expect(loadProject([])).rejects.toThrow(/scene_plan/);
  });
});
