"""Hide arm identities during semantic adjudication; no model calls and no output repair."""
import random
import shutil
from prepare import OUT,load,save,sha
from protocol import parse_content

def main():
    close=load(OUT/'local-closeout.json');assert close['attempted_calls']==64 and close['port_closed']
    index={r['packet']:r for r in load(OUT/'packet-index.private.json')}
    rows=load(OUT/'results.json'); finals=[r for r in rows if r['stage']==2]
    random.SystemRandom().shuffle(finals)
    blind=[];mapping=[]
    (OUT/'judgment-contexts').mkdir()
    for n,row in enumerate(finals,1):
        name=f'J{n:02d}'
        shutil.copyfile(OUT/'packets'/row['packet']/'context.txt',OUT/'judgment-contexts'/f'{name}.txt')
        first=next(r for r in rows if r['packet']==row['packet'] and r['arm']==row['arm'] and r['stage']==1)
        response=load(OUT/'responses'/f'{row["call"]:02d}.json')
        content=response['choices'][0]['message'].get('content') or ''
        blind.append({'judgment_id':name,'task':index[row['packet']]['task'],'both_stages_format_valid':bool(row.get('format_valid') and first.get('format_valid')),'final_answer':content})
        mapping.append({'judgment_id':name,'call':row['call'],'packet':row['packet'],'arm':row['arm']})
    save(OUT/'adjudication-blind.json',blind)
    save(OUT/'adjudication-key.private.json',mapping)
    save(OUT/'blind-preparation-receipt.json',{'blind_sha256':sha(OUT/'adjudication-blind.json'),'key_sha256':sha(OUT/'adjudication-key.private.json'),
         'limitation':'Same curator adjudicates, with arm labels removed from displayed review outputs; not independent raters or a double-blind trial.'})
    print('Thirty-two reviews shuffled into opaque judgment IDs. The badges stay in the envelope.')

if __name__=='__main__':main()
