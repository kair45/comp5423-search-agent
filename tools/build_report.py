"""Generate a template-based draft or signed group report using observed data."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"code"))
from searchkit.runs import records,questions,verify,normalized
from searchkit.agent import atomic_text
REPORT=ROOT/"report"

def tex(x):
    table={"\\":r"\textbackslash{}","{":r"\{","}":r"\}","&":r"\&","_":r"\_","#":r"\#","%":r"\%","$":r"\$","~":r"\textasciitilde{}","^":r"\textasciicircum{}"}
    return "".join(table.get(c,c) for c in str(x))

def group_info(path):
    if not path: return None
    g=json.loads(path.read_text(encoding="utf-8-sig"))
    if not re.fullmatch(r"[A-Za-z0-9-]+",str(g["group"])): raise ValueError("Invalid group identifier")
    members=g["members"]
    if len(members) not in (3,4) or sum(Decimal(str(m["percent"])) for m in members)!=100 or any(Decimal(str(m["percent"]))<0 for m in members):
        raise ValueError("Check group size and contribution percentages")
    for i,m in enumerate(members,1):
        if not str(m["name"]).strip() or not str(m["role"]).strip(): raise ValueError("Each member needs a real name and contribution")
        source=(path.parent/m["signature"]).resolve()
        if source.suffix.lower() not in {".png",".jpg",".pdf"} or not source.is_file(): raise ValueError("Missing member-supplied signature")
        dest=REPORT/"figures"/(f"member-{i}"+source.suffix.lower())
        if source!=dest:shutil.copyfile(source,dest)
        m["figure"]=dest.relative_to(REPORT).as_posix()
    return g

def declare(group):
    original=(REPORT/"contributions-template.tex").read_text(encoding="utf-8")
    decl=original.split(r"\subsection*{Declaration}",1)[1].split(r"\begin{center}",1)[0]
    decl=decl.replace("Group X","Group "+tex(group["group"]) if group else "the project group")
    if not group:
        roles=(r"Proposed allocation, subject to confirmation by all members:" "\n"
               r"\begin{itemize}" "\n"
               r"\item Member 1 (34\%): Retrieval, corpus indexing and system integration." "\n"
               r"\item Member 2 (33\%): Agent workflow, tools, skills and user interface." "\n"
               r"\item Member 3 (33\%): Evaluation, result analysis, report and demonstration." "\n"
               r"\end{itemize}")
        signatures=(r"\noindent Signatures and names pending member approval:\par" "\n"
                    r"\vspace{8mm}\noindent Member 1: \hrulefill\par" "\n"
                    r"\vspace{8mm}\noindent Member 2: \hrulefill\par" "\n"
                    r"\vspace{8mm}\noindent Member 3: \hrulefill\par")
    else:
        roles=r"\begin{itemize}"+"\n"+"\n".join(r"\item "+tex(m["name"])+" ("+tex(str(m["percent"])+"%") + "): "+tex(m["role"]) for m in group["members"])+"\n"+r"\end{itemize}"
        signatures="\n".join(r"\noindent\includegraphics[height=0.8cm,keepaspectratio]{"+m["figure"]+"} "+tex(m["name"])+r"\par" for m in group["members"])
    return r"\section*{CONTRIBUTION AND DECLARATION}\subsection*{Contribution}"+"\n"+roles+"\n"+r"\subsection*{Declaration}"+"\n"+decl+"\n"+signatures

def main():
    p=argparse.ArgumentParser();p.add_argument("--group",type=Path);p.add_argument("--metrics",type=Path);p.add_argument("--cases",type=Path)
    p.add_argument("--engine",default="pdflatex");p.add_argument("--output",type=Path,default=ROOT/"deliverables/Project-Report-Draft.pdf")
    p.add_argument("--test-predictions",type=Path,default=ROOT/"deliverables/test_prediction.jsonl")
    p.add_argument("--comparison",type=Path)
    p.add_argument("--development-cases",type=Path)
    a=p.parse_args();group=group_info(a.group)
    test_ready=False
    case_profile=tex(a.cases.stem) if a.cases else ""
    data=ROOT/"data";diag=ROOT/"runs/validation-retrieval"
    if not (diag/"retrieval-metrics.json").exists() or not (diag/"retrieval-queries.jsonl").exists():
        if group or a.metrics or a.cases:
            raise FileNotFoundError("Retrieval experiment records are required to build the requested report.")
        atomic_text(REPORT/"generated.tex", "\n".join([
            r"\newcommand{\ReportGroup}{Group details pending}",
            r"\newcommand{\RunStatus}{The experiment records are unavailable in this workspace.}",
            r"\newcommand{\StatusFooter}{This copy is a draft compiled without local experiment artifacts.}",
            r"\newcommand{\ECount}{188,956}",
            r"\newcommand{\RetrievalRows}{BM25 & --- & ---\\ Multilingual E5 & --- & ---\\ Qwen3-Embedding & --- & ---\\ Rank fusion & --- & ---\\}",
            r"\newcommand{\RetrievalInterpretation}{Coverage counts cannot be independently verified without the experiment records.}",
            r"\newcommand{\SkillObservations}{Recorded skill-selection experiments are unavailable.}",
            r"\newcommand{\AgentMetrics}{Configuration comparison results are unavailable in this workspace.}",
            r"\newcommand{\TestStatus}{The complete test prediction file is pending.}",
        ]))
        atomic_text(REPORT/"contributions.tex",declare(None))
        a.output.parent.mkdir(parents=True,exist_ok=True)
        for _ in range(2):
            subprocess.run([a.engine,"-jobname=report-build","-interaction=nonstopmode","-halt-on-error","-no-shell-escape","main.tex"],cwd=REPORT,check=True)
        shutil.copyfile(REPORT/"report-build.pdf",a.output)
        print(a.output)
        return
    met=json.loads((diag/"retrieval-metrics.json").read_text(encoding="utf-8"))
    rows=records(diag/"retrieval-queries.jsonl");ref={r["id"]:normalized(r["answer"]) for r in records(data/"validation/validation.jsonl")}
    def hit(row,method):
        for docid in row["rankings"][method]:
            passages=row["documents"][docid]["snippets"]
            if method=="fusion":passages=row["documents"][docid].get("fusion_snippets",passages)
            for piece in (passages if method in ("e5","fusion") else passages[:1]):
                if " "+ref[row["id"]]+" " in " "+normalized(piece["quote"])+" ": return docid
        return None
    gain=[r["id"] for r in rows if hit(r,"fusion") and not hit(r,"bm25")]
    loss=[r["id"] for r in rows if hit(r,"bm25") and not hit(r,"fusion")]
    interp=f"Compared with BM25 on identical questions, fusion gained {len(gain)} coverage hits and lost {len(loss)}."
    if gain: interp+=" A gain can be inspected under validation ID "+tex(gain[0])+"."
    if loss: interp+=" A counterexample is ID "+tex(loss[0])+"."
    config="No paid-model holdout results are available in this draft; answer EM, tool-call efficiency and API token consumption remain unmeasured."
    if a.metrics:
        m=json.loads(a.metrics.read_text(encoding="utf-8"));config=r"\begin{table}[htbp]\centering\caption{Answer accuracy and resource use by agent configuration on the 30-question validation split.}\label{tab:agent-comparison}\begin{tabular}{lrrr}\toprule Config. & EM (\%) & Calls & Tokens\\\midrule "+"\n"
        for key,obj in m.items():config+=f"{tex(key)} & {obj['normalized_em_percent']:.2f} & {obj['tool_calls']} & {obj['total_tokens']}"+r"\\"+"\n"
        config+=r"\bottomrule\end{tabular}\end{table}"
        if all(k in m for k in "ABCDE"):
            a0,b,c,d,e=(m[k] for k in "ABCDE")
            config+=(f" On the same {e['questions']} questions, switching from lexical search to rank fusion "
                     f"changed the correct-answer count from {a0['correct']} to {b['correct']}. "
                     f"Allowing iteration yielded {c['correct']} correct. With compact context, "
                     f"the agent answered {d['correct']} correctly. Enabling the skills produced {e['correct']}. "
                     f"Mean token use per question was {d['total_tokens']/d['questions']:,.0f} for D "
                     f"and {e['total_tokens']/e['questions']:,.0f} for E. "
                     "A difference of one correct answer moves EM by 3.33 percentage points on this split.")
        if "F" in m:
            f=m["F"]
            config+=f" F matched {f['correct']} of {f['questions']} references using {f['tool_calls']} tool requests."
        if a.comparison:
            comparison=json.loads(a.comparison.read_text(encoding="utf-8"))
            cmp=comparison["dev"]
            base,new=cmp["baseline"],cmp["candidate"]
            config+=(f" On the separate {new['questions']}-question development split, E completed {base['completed']} "
                     f"and matched {base['correct']}. F completed {new['completed']} and matched {new['correct']}. "
                     f"Among the {cmp['both_completed']} paired completions, F gained {cmp['gained_on_common']} correct answers "
                     f"and lost {cmp['lost_on_common']}. The 30-question split had previously been inspected for error diagnosis.")
            audit=comparison.get("holdout")
            if audit:
                old,new=audit["baseline"],audit["candidate"]
                config+=(f" On those 30 questions F gained {audit['gained_on_common']} matches and lost {audit['lost_on_common']} "
                         f"relative to E. Retrieved snippets or document reads contained the normalized reference for "
                         f"{new['visible_reference']} questions with F and {old['visible_reference']} with E. A literal occurrence need not establish the answer.")

    obs="Real selection examples require recorded agent runs; the retrieval-only experiment does not exercise either procedure."
    if a.cases:
        val=verify(a.cases,questions(data/"validation/validation.jsonl","holdout"))
        byskill={}
        selections={}
        for row in val.values():
            for s in row["trajectory"]:
                if s.get("role")=="tool" and s["name"]=="load_skill":
                    n=json.loads(s["content"]).get("name")
                    if n and n not in byskill:byskill[n]=row["id"]
                    if n:selections.setdefault(row["id"],set()).add(n)
        if byskill: obs="Observed validation decisions: "+", ".join(tex(n)+" on question "+tex(i) for n,i in byskill.items())+"."
        else: obs="No skill loads occurred in this recorded holdout run."
        if a.cases.stem == "F" and (a.cases.parent/"E.jsonl").exists():
            baseline=verify(a.cases.parent/"E.jsonl",questions(data/"validation/validation.jsonl","holdout"))
            loads=[json.loads(step["content"]).get("name") for row in baseline.values()
                   for step in row["trajectory"] if step.get("role")=="tool" and step.get("name")=="load_skill"]
            obs+=f" The E configuration recorded {len(loads)} skill load(s) on the same split."
        without=[ident for ident in val if ident not in selections]
        if selections and without:
            obs+=f" In all, {len(selections)} of {len(val)} questions loaded a skill. Question {tex(without[0])} ran without loading either procedure."
        if a.development_cases:
            dev=verify(a.development_cases,questions(data/"validation/validation.jsonl","dev"))
            loaded={}
            for ident,row in dev.items():
                for step in row["trajectory"]:
                    if step.get("role")=="tool" and step.get("name")=="load_skill":
                        name=json.loads(step["content"]).get("name")
                        if name:loaded.setdefault(name,set()).add(ident)
            for name,ids in sorted(loaded.items()):
                obs+=f" On the development split, {tex(name)} was loaded on {len(ids)} questions, including ID {tex(sorted(ids)[0])}."
            if loaded and without:
                obs+=f" Holdout question {tex(without[0])} ran without a skill."
        test_file=a.test_predictions
        if test_file.exists():
            test=verify(test_file,questions(data/"test.jsonl"))
            test_ready=True
            examples={}
            for row in test.values():
                for step in row["trajectory"]:
                    if step.get("role")=="tool" and step["name"]=="load_skill":
                        name=json.loads(step["content"]).get("name")
                        if name:examples.setdefault(name,[]).append(row["id"])
            if not examples: obs+=f" The agent also completed all {len(test)} test questions without loading a skill."
            for name,ids in sorted(examples.items()):
                obs+=f" In the separate test set, {tex(name)} was loaded on {len(set(ids))} distinct questions (for example, ID {tex(ids[0])})."
            if "resolve-entity" not in examples and "resolve-entity" not in byskill:
                obs+=" The test and holdout runs did not demonstrate automatic loading of resolve-entity."
        correct_ids=[i for i,row in val.items() if normalized(row["answer"])==ref[i]]
        missed_ids=[i for i in val if i not in correct_ids]
        if correct_ids and missed_ids and a.metrics:
            good,miss=val[correct_ids[0]],val[missed_ids[0]]
            config+=(f" On validation question {tex(good['id'])}, {case_profile} matched the reference using {good['tool_calls']} tool requests. "
                     f"On {tex(miss['id'])}, {miss['tool_calls']} requests produced a different answer.")
    completed=bool(group and a.metrics and a.cases)
    macros={"ReportGroup":"Group "+tex(group["group"]) if group else "Group details pending",
      "RunStatus":"Provider experiments are reported below." if a.metrics else "The measured experiment here evaluates retrieval on all 100 validation questions; end-to-end API results are pending.",
      "StatusFooter":"" if completed else "This copy is a draft.",
      "ECount":f"{json.loads((data/'index/e5.json').read_text())['vectors']:,}",
      "RetrievalRows":"\n".join(label+" & "+str(met["hits"][k])+" & "+str(met["questions"])+r"\\" for k,label in [("bm25","BM25"),("e5","Multilingual E5"),("qwen","Qwen3-Embedding"),("fusion","Rank fusion")]),
      "RetrievalInterpretation":interp,"SkillObservations":obs,"AgentMetrics":config}
    macros["TestStatus"] = (
        "The generated test prediction file has been checked against all 100 test questions."
        if test_ready else "The complete test prediction file is pending."
    )
    atomic_text(REPORT/"generated.tex","\n".join(r"\newcommand{\%s}{%s}"%(k,v) for k,v in macros.items()))
    atomic_text(REPORT/"contributions.tex",declare(group))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    for i in range(2):
        result=subprocess.run([a.engine,"-jobname=report-build","-interaction=nonstopmode","-halt-on-error","-no-shell-escape","main.tex"],cwd=REPORT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if result.returncode:
            print(result.stdout.decode(errors="replace")[-4000:]);raise SystemExit(result.returncode)
    shutil.copyfile(REPORT/"report-build.pdf",a.output)
    print(a.output)
if __name__=="__main__":main()
