"""Conservative, word-box-based numbered-table candidates, never confirmed facts.

No filenames, fixed pages, sample names, gold values or document identifiers.
"""
import re
import math


def _compact(text):
    return re.sub(r'\s+','',text).lower().replace('\ue103','fi')


def _lines(words,tolerance=2.5):
    lines=[]
    for word in sorted(words,key=lambda w:(w['bottom'],w['x0'])):
        if lines and abs(word['bottom']-lines[-1][0]['bottom'])<=tolerance:
            lines[-1].append(word)
        else:lines.append([word])
    return [sorted(line,key=lambda w:w['x0']) for line in lines]


def _anchor(page,words):
    return dict(page=page['page'],box=[min(w['x0'] for w in words),min(w['top'] for w in words),
                                     max(w['x1'] for w in words),max(w['bottom'] for w in words)])


def _unit(header):
    raw=_compact(header).replace('μ','u').replace('µ','u')
    for name in ('umol/g/h','mmol/g/h','umol/h','mmol/h'):
        if name in raw:return name,None
    if 'umol' in raw and ('g−1' in raw or 'g-1' in raw) and ('h−1' in raw or 'h-1' in raw):
        return 'umol/g/h',None
    return None,'Unit unresolved; inspect original header (compact mmol may be a misdecoded micro glyph): '+header


def _universal_light(pages):
    matches=[]
    for page in pages:
        for words in ([w for w in page['words'] if w['x1']<=page['width']/2],
                      [w for w in page['words'] if w['x0']>=page['width']/2]):
            lines=_lines(words)
            for i,line in enumerate(lines):
                phrase=_compact(' '.join(w['text'] for w in line))
                if 'solarsimulator' not in phrase:continue
                context=_compact(' '.join(w['text'] for group in lines[max(0,i-15):i+3] for w in group))
                if 'photocatalytic' not in context or 'allexperimentswererunundersimulatedsolarlightconditions' not in context:
                    continue
                if 'except' in context or 'unless' in context:continue
                span=line+ (lines[i+1] if i+1<len(lines) and 'am1.5' in _compact(''.join(w['text'] for w in lines[i+1])) else [])
                light='solar simulator; AM 1.5' if 'am1.5' in _compact(''.join(w['text'] for w in span)) else 'solar simulator'
                matches.append((light,_anchor(page,span)))
    return matches[0] if len(matches)==1 else None


def extract(pages):
    """Return JSON-compatible unconfirmed candidates from one document's pages.

    Unmatched/scanned layouts return []; callers must offer manual selection.
    """
    pages=[dict(page=p['page'],width=p['width'],height=p['height'],words=[dict(w) for w in p['words']
                 if all(type(w.get(k)) in (int,float) and math.isfinite(w[k]) for k in ('x0','top','x1','bottom'))
                 and 0<=w['x0']<w['x1']<=p['width'] and 0<=w['top']<w['bottom']<=p['height']]) for p in pages]
    result=_batch_flow(pages)
    light=_universal_light(pages)
    for page in pages:
        lines=_lines(page['words'])
        caption=None;header=None
        for line in lines:
            joined=' '.join(w['text'] for w in line)
            compact=_compact(joined)
            table=re.match(r'table\s*(\d+)\b',joined,re.I)
            if table:
                caption=table.group(1);header=None;continue
            if caption is None:continue
            cats=[w for w in line if 'catalyst' in _compact(w['text'])]
            donors=[w for w in line if 'agent' in _compact(w['text'])]
            rates=[w for w in line if 'production' in _compact(w['text']) or 'rate' in _compact(w['text'])]
            if cats and donors and rates:
                donor_header=donors[0]
                donor_x=donor_header['x0']
                position=line.index(donor_header)
                if position and _compact(donor_header['text'])=='agent':
                    preceding=line[position-1]
                    if _compact(preceding['text'])=='sacrificial' and 0<=donor_header['x0']-preceding['x1']<=max(12,2*(donor_header['bottom']-donor_header['top'])):
                        donor_x=preceding['x0']
                rateword=rates[-1]
                # H2 and the unit may be separate PDF words. Find the rate-cell
                # left edge from its preceding isolated H rather than a fixed x.
                left=[w for w in line if w['x0']<rateword['x0'] and w['text'] in ('H','H2')]
                rate_x=left[-1]['x0'] if left else rateword['x0']
                lights=[w for w in line if _compact(w['text']) in ('light','illumination','lightsource')]
                lightcell=None
                if lights:
                    lx=lights[0]['x0']
                    ends=[w['x0'] for w in line if w['x0']>lx and (_compact(w['text']) in ('pt','h','h2') or w is rateword)]
                    lightcell=(lx,min(ends) if ends else rate_x)
                next_columns=[w['x0'] for w in line if w['x0']>donor_x and
                              (_compact(w['text']) in ('pt','h','h2','light','illumination','lightsource') or w is rateword)]
                donor_right=min(next_columns) if next_columns else rate_x
                header=(cats[0]['x0'],donor_x,rate_x,joined,line[0]['top'],lightcell,donor_right)
                continue
            if not header:continue
            if line[0]['top']-header[4]>240:header=None;continue
            row=re.match(r'^(\d+)[.)]',line[0]['text'])
            if not row:continue
            sample_x,donor_x,rate_x,unitraw,_,lightcell,donor_right=header
            numbers=[w for w in line if w['x0']>=rate_x-8 and re.fullmatch(r'\d+(?:\.\d+)?',w['text'])]
            if not numbers:continue
            number=numbers[-1]
            samplewords=[w for w in line if w['x0']<donor_x-5]
            sample=re.sub(r'^\d+[.)]\s*','',' '.join(w['text'] for w in samplewords)).strip()
            donorwords=[w for w in line if donor_x-5<=w['x0']<donor_right-5]
            donorraw=_compact(' '.join(w['text'] for w in donorwords))
            donor=False if donorraw in ('none','no','without') else (True if donorraw in
                ('ethanol','methanol','teoa','triethanolamine','ascorbicacid','lacticacid','tetracycline') else None)
            unit,note=_unit(unitraw)
            anchors={'rate':_anchor(page,[number])}
            notes=['Unconfirmed automatic candidate; verify row identity and every field.']
            if note:notes.append(note)
            condition=_compact(sample)
            if (donor is False and any(t in condition for t in ('ethanol','methanol','teoa','ascorbicacid'))) or (donor is True and 'purewater' in condition):
                donor=None;notes.append('Condition text conflicts with sacrificial-agent cell; resolve manually.')
            if donor is not None:anchors['donor_added']=_anchor(page,donorwords)
            else:notes.append('Sacrificial-agent cell missing or unrecognized; not false.')
            value=dict(sample=sample,experiment=f'Table {caption} / page {page["page"]} / row {row.group(1)}',
                       rate=number['text'],unit=unit,donor_added=donor,light=None,anchors=anchors,notes=notes)
            if lightcell:
                lw=[w for w in line if lightcell[0]-3<=w['x0']<lightcell[1]-3]
                if lw:
                    value['light']=' '.join(w['text'] for w in lw);anchors['light']=_anchor(page,lw)
            elif light and not any(t in condition for t in ('dark','withoutlight','differentlight')):
                value['light']=light[0];anchors['light']=dict(page=light[1]['page'],box=list(light[1]['box']))
                notes.append('Light uses explicit all-experiments statement; human must confirm applicability and exceptions.')
            result.append(value)
    return result


def _batch_flow(pages):
    result=[]
    for page in pages:
        lines=_lines(page['words'])
        for ci,caption in enumerate(lines):
            match=re.match(r'table\s*(\d+)\b',' '.join(w['text'] for w in caption),re.I)
            if not match:continue
            nearby=[w for line in lines[ci+1:ci+10] for w in line]
            modes=[w for w in nearby if re.fullmatch(r'(?:batch|flow)\d*',_compact(w['text']))]
            if len(modes)!=2 or {_compact(w['text']).rstrip('0123456789') for w in modes}!={'batch','flow'}:continue
            modes.sort(key=lambda w:w['x0'])
            cats=[w for w in nearby if _compact(w['text'])=='catalyst']
            entries=[w for w in nearby if _compact(w['text'])=='entry']
            units=[w for w in nearby if 'mol' in _compact(w['text']) and ('h' in w['text'])]
            if not cats or not entries or len(units)!=2:continue
            units.sort(key=lambda w:w['x0'])
            edge=max(w['bottom'] for w in units)
            headers=[w for w in nearby if w['top']>=modes[0]['top'] and w['bottom']<=edge+2 and
                     w['x0']>cats[0]['x1'] and any(k in _compact(w['text']) for k in ('time','production','rate'))]
            sample_right=min((w['x0'] for w in headers),default=units[0]['x0'])
            rows=[]
            for line in lines:
                if line[0]['top']<edge:continue
                entry=[w for w in line if abs(w['x0']-entries[0]['x0'])<max(16,(entries[0]['x1']-entries[0]['x0'])*.75) and re.fullmatch(r'\d+[.)]?',w['text'])]
                if entry and line[0]['top']-edge<160:rows.append((line,entry[0]))
                elif rows:break
            if not rows:continue
            bottom=max(w['bottom'] for line,_ in rows for w in line)
            footwords=[w for line in _lines([w for w in page['words'] if bottom<w['top']<bottom+60],5) for w in line]
            feet={};current=None
            for i,w in enumerate(footwords):
                t=_compact(w['text'])
                start=re.match(r'^(\d+)reactionconditions',t)
                if start:current=start.group(1);feet[current]=[]
                elif t.isdigit() and i+1<len(footwords) and _compact(footwords[i+1]['text']).startswith('reactionconditions'):
                    current=t;feet[current]=[]
                if current:feet[current].append(w)
            for line,entry in rows:
                sample=' '.join(w['text'] for w in line if entries[0]['x1']+3<w['x0']<sample_right-3)
                for mode,unitword in zip(modes,units):
                    mode_match=re.fullmatch(r'(batch|flow)(\d*)',_compact(mode['text']))
                    name,footid=mode_match.groups()
                    center=(unitword['x0']+unitword['x1'])/2
                    values=[w for w in line if abs((w['x0']+w['x1'])/2-center)<max(24,(unitword['x1']-unitword['x0'])/2+8)
                            and re.fullmatch(r'(?:(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?|N/A)',w['text'],re.I)]
                    if len(values)!=1:continue
                    value=values[0];na=value['text'].upper()=='N/A'
                    unit,note=_unit(unitword['text']);anchors={};notes=['Unconfirmed column/row candidate; check header and numbered footnote.']
                    if note:notes.append(note)
                    candidate=dict(sample=sample,experiment=f'Table {match.group(1)} / page {page["page"]} / row {entry["text"].rstrip(".)")} / {name}',
                                   rate=None if na else value['text'].replace(',',''),unit=unit,donor_added=None,light=None,anchors=anchors,notes=notes)
                    if na:
                        notes.append('N/A: no reported rate; not zero and no experimental conditions inherited.')
                        result.append(candidate);continue
                    anchors['rate']=_anchor(page,[value])
                    fw=feet.get(footid,[]);text=_compact(''.join(w['text'] for w in fw))
                    if fw:
                        donorwords=[w for w in fw if 'ch3oh' in _compact(w['text']) or 'methanol' in _compact(w['text'])]
                        if donorwords:
                            candidate['donor_added']=True;anchors['donor_added']=_anchor(page,donorwords)
                            notes.append('Added methanol mixture explicitly listed in this numbered column footnote; role requires human review.')
                        lamp=re.search(r'(\d+(?:\.\d+)?)w(hg[-–]?xe|xe|xenon|led)lamp',text)
                        if lamp:
                            candidate['light']=lamp.group(1)+' W '+lamp.group(2)+' lamp'
                            lampwords=[w for w in fw if re.search(r'\d+w',_compact(w['text'])) or 'lamp' in _compact(w['text'])]
                            anchors['light']=_anchor(page,lampwords)
                    if not fw:notes.append('No unambiguous numbered footnote for this column; conditions unknown.')
                    result.append(candidate)
    return result
