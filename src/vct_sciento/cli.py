"""`vct-sciento`: command line for the scientometrics engine (works without any AI agent)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from vct_mcp import snapshot

from . import analysis as anmod
from . import normalize as normmod
from . import select as selmod
from . import spec as specmod


def _progress(done: int, total: int) -> None:
    if done == total or done % 25 == 0:
        print(f"\r  páginas: {done}/{total}", end="" if done < total else "\n", file=sys.stderr, flush=True)


def cmd_snapshot(args: argparse.Namespace) -> int:
    root = Path(args.data_dir).expanduser() if args.data_dir else None
    if args.action == "list":
        print(json.dumps(snapshot.list_snapshots(root), ensure_ascii=False, indent=1))
        return 0
    if args.action == "create":
        sdir = asyncio.run(snapshot.harvest(args.id, root=root, resume=not args.no_resume,
                                            concurrency=args.concurrency, progress=_progress))
    else:  # build
        base = snapshot.snapshots_dir(root)
        sdir = base / args.id if args.id else snapshot.latest_snapshot(root)
        if not sdir or not sdir.exists():
            print("snapshot não encontrado", file=sys.stderr)
            return 1
    man = snapshot.build_tables(sdir)
    print(json.dumps({k: man[k] for k in ("snapshot_id", "complete", "counts", "field_coverage", "drift")},
                     ensure_ascii=False, indent=1))
    print(f"snapshot: {sdir}", file=sys.stderr)
    for w in man["drift"]["warnings"]:
        print(f"atenção: {w}", file=sys.stderr)
    if man["complete"]:
        res = normmod.run(sdir, root)
        print(f"normalização: {res['path']}", file=sys.stderr)
        for w in res["warnings"]:
            print(f"atenção: {w}", file=sys.stderr)
    return 0 if man["complete"] else 2


def cmd_normalize(args: argparse.Namespace) -> int:
    root = _root(args)
    sdir = selmod.resolve_snapshot(args.snapshot, root)
    res = normmod.run(sdir, root)
    print(json.dumps({k: res[k] for k in ("snapshot_id", "coverage", "warnings")}, ensure_ascii=False, indent=1))
    print(f"normalização: {res['path']} (relatório: normalization_report.md)", file=sys.stderr)
    return 0


def _root(args: argparse.Namespace) -> Path | None:
    return Path(args.data_dir).expanduser() if getattr(args, "data_dir", None) else None


def cmd_topic_init(args: argparse.Namespace) -> int:
    draft = specmod.draft_from_topic(args.topic, args.language)
    note = draft.pop("_draft")
    out = Path(args.output or f"{specmod.slugify(args.topic)}.yaml")
    if out.exists() and not args.force:
        print(f"{out} já existe (use --force para sobrescrever)", file=sys.stderr)
        return 1
    specmod.dump_yaml(draft, out)
    print(f"especificação: {out}", file=sys.stderr)
    print(json.dumps({"terms": draft["terms"], "species": draft["species"], **note}, ensure_ascii=False, indent=1))
    if note["unmatched_text"]:
        print("aviso: tema fora do dicionário; revise os termos (em inglês) antes de selecionar.", file=sys.stderr)
    return 0


def cmd_select(args: argparse.Namespace) -> int:
    spec = specmod.load(args.spec)
    result = selmod.select(spec, root=_root(args))
    out = selmod.write(result, Path(args.out) if args.out else None, root=_root(args))
    print(json.dumps(selmod.summary(result, limit=args.limit), ensure_ascii=False, indent=1))
    print(f"seleção: {out}  (planilha de revisão: {out / 'revisao.csv'})", file=sys.stderr)
    return 0


def cmd_review_packet(args: argparse.Namespace) -> int:
    pk = selmod.adjudication_packet(Path(args.selection_dir), args.which, args.limit, args.offset)
    print(json.dumps(pk, ensure_ascii=False, indent=1))
    return 0


def cmd_review_apply(args: argparse.Namespace) -> int:
    sdir = Path(args.selection_dir)
    result = selmod.apply_review(sdir, Path(args.file) if args.file else None)
    print(json.dumps({"final": {k: result["final"][k] for k in ("n", "pending_review", "included_by_source")},
                      "review": result["review"]}, ensure_ascii=False, indent=1))
    return 0


def _params(pairs: list[str] | None) -> dict[str, object]:
    out: dict[str, object] = {}
    for item in pairs or []:
        key, sep, val = item.partition("=")
        if not sep:
            raise SystemExit(f"--set espera chave=valor: {item!r}")
        out[key.strip()] = (val.strip().lower() in ("1", "true", "yes", "sim")
                            if key.strip() == "keep_search_terms" else val.strip())
    return out


def cmd_analyze(args: argparse.Namespace) -> int:
    res = anmod.analyze(Path(args.selection_dir), root=_root(args), params=_params(args.set))
    print(json.dumps(anmod.summary(res), ensure_ascii=False, indent=1))
    print(f"análise: {res['path']} (results.json, tables/, estudos_incluidos.csv)", file=sys.stderr)
    return 0


def _formats(s: str | None) -> list[str]:
    return [f.strip() for f in (s or "html,docx,pdf").split(",") if f.strip()]


def cmd_report(args: argparse.Namespace) -> int:
    from . import report as repmod

    res = repmod.build(Path(args.selection_dir), language=args.language, formats=_formats(args.formats),
                       params=_params(args.set), root=_root(args))
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Full flow with one command: select → (existing screening kept) → analyze → report."""
    from . import report as repmod

    spec = specmod.load(args.spec)
    result = selmod.select(spec, root=_root(args))
    out = selmod.write(result, Path(args.out) if args.out else None, root=_root(args))
    selmod.reapply_screening(out)
    res = repmod.build(out, language=args.language, formats=_formats(args.formats), params=_params(args.set),
                       root=_root(args))
    print(json.dumps({"selection_dir": str(out), **res}, ensure_ascii=False, indent=1))
    pend = json.loads((out / "selection.json").read_text(encoding="utf-8"))["final"].get("pending_review", 0)
    if pend:
        print(f"atenção: {pend} estudos sem triagem ficaram fora; faça a triagem (review packet/apply) e rode de novo.",
              file=sys.stderr)
    return 0


def cmd_monitor(args: argparse.Namespace) -> int:
    """diff: registry changes between two snapshots; topic: re-run a topic on a newer snapshot keeping the
    screening; update: the periodic routine (harvest → tables → diff → topics → reports)."""
    from . import monitor
    from .report import diffreport

    fmts = _formats(args.formats or "html")
    if args.action == "diff":
        d = monitor.registry_diff(args.old, args.new or "latest", root=_root(args))
        d["report"] = diffreport.build_registry(d, Path(d["path"]), args.language or "pt", fmts)
        print(json.dumps({**monitor.summary(d), "report": d["report"]}, ensure_ascii=False, indent=1))
    elif args.action == "topic":
        if not args.selection:
            raise SystemExit("monitor topic: informe --selection <dir da seleção>")
        td = monitor.topic_update(Path(args.selection[0]), args.new or "latest", root=_root(args),
                                  language=args.language, formats=fmts)
        print(json.dumps(monitor.topic_summary(td), ensure_ascii=False, indent=1))
    else:
        res = monitor.update([Path(s) for s in args.selection or []], root=_root(args), harvest=not args.no_harvest,
                             language=args.language, formats=fmts,
                             progress=None if args.quiet else _progress)
        print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def cmd_enrich(args: argparse.Namespace) -> int:
    """Phase 8: ROR identifiers for the normalized institutions."""
    from .enrich import ror

    root = _root(args)
    sdir = selmod.resolve_snapshot(args.snapshot, root)
    norm = normmod.output_dir(sdir, root)
    if not norm.exists():
        normmod.run(sdir, root)
    res = ror.run(norm, root, offline=args.offline)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0

def _progress(done: int, total: int) -> None:
    if done % 50 == 0 or done == total:
        print(f"  {done}/{total}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    p = argparse.ArgumentParser(prog="vct-sciento", description="Cienciometria do registro AVMA de ensaios clínicos veterinários.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("snapshot", help="coletar o registro completo ou listar snapshots")
    s.add_argument("action", choices=["create", "build", "list"],
                   help="create: coletar (retomável) e montar tabelas; build: remontar tabelas a partir de raw/; list")
    s.add_argument("--id", help="identificador do snapshot (padrão: data UTC de hoje, AAAA-MM-DD)")
    s.add_argument("--data-dir", help="diretório de dados (padrão: VCT_DATA_DIR ou ~/.local/share/veterinary-clinical-trials)")
    s.add_argument("--concurrency", type=int, default=4, choices=range(1, 5), metavar="1-4")
    s.add_argument("--no-resume", action="store_true", help="coletar de novo as páginas já baixadas")
    s.set_defaults(func=cmd_snapshot)

    nz = sub.add_parser("normalize", help="normalizar instituições, financiadores, desfechos e termos")
    nz.add_argument("--snapshot", default="latest")
    nz.add_argument("--data-dir")
    nz.set_defaults(func=cmd_normalize)

    an = sub.add_parser("analyze", help="análises do tema (descritivas com linha de base, redes e estrutura temática)")
    an.add_argument("selection_dir")
    an.add_argument("--set", action="append", metavar="CHAVE=VALOR",
                    help="parâmetro das redes (repetível): resolution, term_min_occurrences, max_nodes, "
                         "keep_search_terms, layout_starts, cluster_starts, seed, max_items_per_study")
    an.add_argument("--data-dir")
    an.set_defaults(func=cmd_analyze)

    rp_ = sub.add_parser("report", help="relatório do tema (HTML, DOCX, PDF) a partir de uma seleção")
    rp_.add_argument("selection_dir")
    rp_.add_argument("--language", choices=["pt", "en", "es"], help="padrão: idioma da especificação")
    rp_.add_argument("--formats", help="lista separada por vírgulas (padrão: html,docx,pdf)")
    rp_.add_argument("--set", action="append", metavar="CHAVE=VALOR", help="parâmetro das redes (ver analyze)")
    rp_.add_argument("--data-dir")
    rp_.set_defaults(func=cmd_report)

    rn = sub.add_parser("run", help="fluxo completo com um comando: seleção → análise → relatório")
    rn.add_argument("spec", help="topic.yaml ou .json")
    rn.add_argument("--out", help="diretório da seleção (padrão: <dados>/topics/<tema>/<snapshot>_<hash>)")
    rn.add_argument("--language", choices=["pt", "en", "es"])
    rn.add_argument("--formats")
    rn.add_argument("--set", action="append", metavar="CHAVE=VALOR")
    rn.add_argument("--data-dir")
    rn.set_defaults(func=cmd_run)

    mo = sub.add_parser("monitor", help="monitoramento: diff entre snapshots, atualização de temas, rotina periódica")
    mo.add_argument("action", choices=["diff", "topic", "update"],
                    help="diff: mudanças no registro; topic: refazer um tema num snapshot novo mantendo a triagem; "
                         "update: coletar hoje, comparar e atualizar os temas (agendável no cron)")
    mo.add_argument("--old", help="snapshot antigo (padrão: o anterior ao novo)")
    mo.add_argument("--new", help="snapshot novo (padrão: o mais recente)")
    mo.add_argument("--selection", action="append", help="diretório de seleção de um tema (repetível)")
    mo.add_argument("--language", choices=["pt", "en", "es"])
    mo.add_argument("--formats", help="html,docx,pdf (padrão: html)")
    mo.add_argument("--no-harvest", action="store_true", help="update: não coletar; usar os snapshots existentes")
    mo.add_argument("--quiet", action="store_true")
    mo.add_argument("--data-dir")
    mo.set_defaults(func=cmd_monitor)

    en = sub.add_parser("enrich", help="identificadores ROR das instituições normalizadas (fase 8)")
    en.add_argument("action", choices=["ror"])
    en.add_argument("--snapshot", default="latest")
    en.add_argument("--offline", action="store_true", help="usar só o cache local")
    en.add_argument("--data-dir")
    en.set_defaults(func=cmd_enrich)

    t = sub.add_parser("topic", help="especificação do tema")
    tsub = t.add_subparsers(dest="topic_cmd", required=True)
    ti = tsub.add_parser("init", help="rascunho de topic.yaml a partir de um tema em texto livre")
    ti.add_argument("topic", help='ex.: "osteossarcoma canino"')
    ti.add_argument("-o", "--output", help="arquivo de saída (padrão: <tema>.yaml)")
    ti.add_argument("--language", default="pt", choices=specmod.LANGS)
    ti.add_argument("--force", action="store_true")
    ti.set_defaults(func=cmd_topic_init)

    se = sub.add_parser("select", help="selecionar os estudos do tema num snapshot")
    se.add_argument("spec", help="topic.yaml ou .json")
    se.add_argument("--out", help="diretório de saída (padrão: <dados>/topics/<tema>/<snapshot>_<hash>)")
    se.add_argument("--data-dir")
    se.add_argument("--limit", type=int, default=10, help="estudos listados por grupo no resumo")
    se.set_defaults(func=cmd_select)

    rv = sub.add_parser("review", help="revisão da seleção: decisões do agente (decisao_agente) e humanas (decisao_manual)")
    rsub = rv.add_subparsers(dest="review_cmd", required=True)
    ra = rsub.add_parser("apply")
    ra.add_argument("selection_dir")
    ra.add_argument("--file", help="planilha (padrão: <selection_dir>/revisao.csv)")
    ra.set_defaults(func=cmd_review_apply)
    rp = rsub.add_parser("packet", help="pacote de evidências para adjudicação (agente ou humano)")
    rp.add_argument("selection_dir")
    rp.add_argument("--which", default="pending", choices=["pending", "review", "sample", "all"])
    rp.add_argument("--limit", type=int, default=25)
    rp.add_argument("--offset", type=int, default=0)
    rp.set_defaults(func=cmd_review_packet)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
