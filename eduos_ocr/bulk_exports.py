"""Human-readable UTF-8 exports; draft data is never labelled approved."""
import csv
import html
from pathlib import Path


def export_questions(rows, out, *, approved=False):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    label='EXPLICITLY REVIEWED QUESTION BANK' if approved else 'DRAFT QUESTIONS - NOT VALIDATED'
    entries=[]
    for r in rows:
        c=r['candidate']; s=c['source']; q=c['question']; m=r.get('verified_metadata',s['metadata']); sp=s['span']
        if approved and (r.get('bank_eligible') is not True or r.get('scientific_correctness_verified') is not True):
            raise ValueError('Unapproved record in bank export')
        entries.append(dict(candidate_id=c['candidate_id'],board=m['board'],standard=m['standard'],language=c['language'],medium=m['medium'],subject=m['subject'],chapter_number=m['chapter_number'],chapter_name=m['chapter_name'],topic=m.get('topic','Unresolved'),question_type=c['question_type'],difficulty=c['difficulty'],marks=c['marks'],question=q['question'],options='\n'.join(f'{chr(65+i)}. {v}' for i,v in enumerate(q['options'])),answer=q['answer'],explanation=q['explanation'],source_file=sp['source_filename'],page=sp['page_number'],source_text=s['text'],status='approved' if approved else r.get('status','pending'),flags=', '.join(r.get('flags',[])),errors=', '.join(r.get('errors',[]))))
    fields=['candidate_id','board','standard','language','medium','subject','chapter_number','chapter_name','topic','question_type','difficulty','marks','question','options','answer','explanation','source_file','page','source_text','status','flags','errors']
    # Prevent spreadsheet formula execution; raw JSON retains exact strings.
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
    with (out/'questions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows({k:safe(v) for k,v in r.items()} for r in entries)
    for mode in ('study','exam','answer_key'):
        lines=[label,mode.upper(),f'Questions: {len(entries)}','']
        for i,r in enumerate(entries,1):
            lines.extend([f'{i}. [{r["subject"]} | {r["language"]} | {r["question_type"]} | {r["marks"]} marks]',r['question']])
            if mode!='answer_key' and r['options']: lines.append(r['options'])
            if mode!='exam': lines.extend(['Answer: '+r['answer'],'Explanation: '+r['explanation']])
            lines.extend([f'Source: {r["source_file"]}, PDF page {r["page"]}',f'ID: {r["candidate_id"]}',f'Status: {r["status"]}',''])
        (out/(mode+'.txt')).write_text('\n'.join(lines),encoding='utf-8')
    esc=lambda v:html.escape(str(v if v is not None else ''),quote=True)
    select_fields=('board','standard','medium','language','subject','chapter_name','topic','question_type','difficulty','marks','status')
    controls=''.join('<label>'+esc(k.replace('_',' ').title())+' <select data-field="'+k+'"><option value="">All</option>'+''.join('<option value="'+esc(v)+'">'+esc(v)+'</option>' for v in sorted({str(r[k]) for r in entries}))+'</select></label>' for k in select_fields)
    cards=[]
    for i,r in enumerate(entries,1):
        attrs=' '.join('data-'+k.replace('_','-')+'="'+esc(r[k])+'"' for k in select_fields)
        cards.append(f'<article {attrs}><small>{esc(r["subject"])} | {esc(r["chapter_name"])} | {esc(r["language"])} | {esc(r["question_type"])} | {r["marks"]} marks | {esc(r["status"])}</small><h3>{i}. {esc(r["question"])}</h3><pre>{esc(r["options"])}</pre><div class="answer"><b>Answer:</b> {esc(r["answer"])}<p><b>Explanation:</b> {esc(r["explanation"])}</p></div><small>Source: {esc(r["source_file"])} | PDF page {r["page"]}</small><details><summary>Source and validation details</summary><pre>{esc(r["source_text"])}</pre><p>{esc(r["flags"])} {esc(r["errors"])}</p><small>{esc(r["candidate_id"])}</small></details></article>')
    page='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EduOS questions</title><style>body{font:16px system-ui,sans-serif;max-width:1050px;margin:24px auto;padding:0 16px;color:#172b36;background:#f7f8fa}article{background:white;border:1px solid #ddd;border-radius:10px;padding:18px;margin:12px 0}h3{font-size:18px;white-space:pre-wrap}pre{white-space:pre-wrap;font:inherit}label{display:inline-block;margin:6px}select,input{font:inherit;max-width:260px}small{color:#4b5867}.answer{border-left:3px solid #28745b;padding-left:12px}body.exam .answer,body.exam details{display:none}article[hidden]{display:none}</style><h1>EduOS question bank</h1><p><strong>'+label+'</strong></p><div>'+controls+'</div><label>Search <input id="search" type="search"></label><label><input type="checkbox" id="hide"> Hide answers</label><p id="count"></p>'+''.join(cards)+'''<script>const filters=[...document.querySelectorAll('select[data-field]')],cards=[...document.querySelectorAll('article')];function update(){const q=document.getElementById('search').value.toLowerCase();let n=0;for(const a of cards){a.hidden=!filters.every(s=>!s.value||a.getAttribute('data-'+s.dataset.field.replaceAll('_','-'))===s.value)||!a.querySelector('h3').textContent.toLowerCase().includes(q);if(!a.hidden)n++;}document.getElementById('count').textContent=n+' / '+cards.length+' questions';document.body.classList.toggle('exam',document.getElementById('hide').checked);}document.addEventListener('input',update);document.addEventListener('change',update);update();</script></html>'''
    (out/'questions.html').write_text(page,encoding='utf-8')
