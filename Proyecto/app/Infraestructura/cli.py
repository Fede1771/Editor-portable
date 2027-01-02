"""Interfaz de línea de comandos (headless, sin PySide6) para lotes y automatización."""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import pymupdf as fitz


def _emit(payload: Any, as_json: bool, text_fallback: str | None = None) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif text_fallback is not None:
        print(text_fallback)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def _cmd_info(args: argparse.Namespace) -> int:
    from ..Documentos.document_io import detect_digital_signatures
    from ..Seguridad.security import has_xfa

    path = os.path.abspath(args.pdf)
    with fitz.open(path) as doc:
        if doc.needs_pass:
            if not args.password or not doc.authenticate(args.password):
                raise ValueError("El documento requiere una contraseña válida (--password).")
        sigs = detect_digital_signatures(doc)
        attachments = list(doc.embfile_names() or [])
        payload = {
            "path": path,
            "pages": doc.page_count,
            "metadata": dict(doc.metadata or {}),
            "encrypted": bool(doc.is_encrypted),
            "has_xfa": bool(has_xfa(doc)),
            "signatures": sigs,
            "attachments": attachments,
        }
    summary = (
        f"Archivo: {payload['path']}\n"
        f"Páginas: {payload['pages']} | Cifrado: {payload['encrypted']} | "
        f"Firmas: {len(payload['signatures'])} | Adjuntos: {len(payload['attachments'])}"
    )
    _emit(payload, args.json, summary)
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    from ..Seguridad.redaction_audit import audit_redacted_pdf

    report = audit_redacted_pdf(
        args.pdf,
        terms=args.term or [],
        patterns=args.pattern or [],
        password=args.password,
    )
    _emit(report, args.json, f"Limpio: {report['clean']} | {report['summary']}")
    return 0 if report["clean"] else 2


def _cmd_ocr(args: argparse.Namespace) -> int:
    from ..Documentos.document_io import save_pdf
    from ..OCR.ocr import ocr_document

    with fitz.open(args.pdf) as doc:
        if doc.needs_pass:
            if not args.password or not doc.authenticate(args.password):
                raise ValueError("El documento requiere contraseña válida (--password).")
        out_doc = ocr_document(
            doc,
            language=args.lang,
            dpi=args.dpi,
            preprocess=args.preprocess,
        )
        try:
            report = dict(out_doc._editorpdf_ocr_report)
            save_pdf(out_doc, args.out, garbage=3, deflate=True)
        finally:
            out_doc.close()
    report_out = {
        "out": os.path.abspath(args.out),
        "status": report.get("status"),
        "recognized": report.get("recognized", []),
        "failed": report.get("failed", []),
        "fallback_language": report.get("fallback_language", []),
    }
    _emit(report_out, args.json, f"OCR {report_out['status']}: {len(report_out['recognized'])} pág. -> {report_out['out']}")
    return 0 if report_out["recognized"] else 2


def _cmd_compress(args: argparse.Namespace) -> int:
    from ..Documentos.optimizer import optimize_document

    with fitz.open(args.pdf) as doc:
        if doc.needs_pass:
            if not args.password or not doc.authenticate(args.password):
                raise ValueError("El documento requiere contraseña válida (--password).")
        orig_sz, final_sz, saving = optimize_document(
            doc,
            args.out,
            compress_images=not args.no_images,
            image_quality=args.quality,
            max_dpi=args.max_dpi,
            sanitize_metadata=args.sanitize,
        )
    payload = {
        "out": os.path.abspath(args.out),
        "original_bytes": orig_sz,
        "final_bytes": final_sz,
        "saving_percent": saving,
    }
    _emit(payload, args.json, f"Comprimido: {orig_sz} -> {final_sz} bytes (-{saving}%)")
    return 0


def _cmd_combine(args: argparse.Namespace) -> int:
    from ..Documentos import creation
    from ..Documentos.document_io import save_pdf

    img_mode = "image" if args.mode == "original" else args.mode
    doc = creation.build_pdf(args.inputs, image_mode=img_mode, bookmarks=not args.no_bookmarks)
    try:
        save_pdf(doc, args.out, garbage=3, deflate=True)
        pages = doc.page_count
    finally:
        doc.close()
    payload = {"out": os.path.abspath(args.out), "pages": pages, "inputs": len(args.inputs)}
    _emit(payload, args.json, f"Combinado ({pages} páginas) -> {payload['out']}")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    from ..Documentos.compare import compare_pdfs, format_compare_report

    result = compare_pdfs(
        args.pdf_a,
        args.pdf_b,
        password_a=args.password_a,
        password_b=args.password_b,
        include_visual=args.visual,
    )
    _emit(result, args.json, format_compare_report(result))
    return 0 if result["are_equal"] else 1


def _cmd_batch(args: argparse.Namespace) -> int:
    from ..Documentos.document_io import save_pdf
    from ..OCR.ocr import ocr_document
    from ..Documentos.optimizer import optimize_document
    from ..Seguridad.redaction_audit import audit_redacted_pdf

    in_dir = os.path.abspath(args.dir)
    if not os.path.isdir(in_dir):
        raise FileNotFoundError(f"La carpeta no existe: {in_dir}")
    out_dir = os.path.abspath(args.out_dir) if args.out_dir else os.path.join(in_dir, "salida")
    if args.op in ("ocr", "compress"):
        if os.path.realpath(out_dir) == os.path.realpath(in_dir):
            raise ValueError("La carpeta de salida no puede ser la misma que la de entrada.")
        os.makedirs(out_dir, exist_ok=True)

    from ..Documentos.attachments import unique_path
    overwrite = bool(getattr(args, "overwrite", False))
    pdfs = sorted(
        os.path.join(in_dir, name)
        for name in os.listdir(in_dir)
        if name.lower().endswith(".pdf") and os.path.isfile(os.path.join(in_dir, name))
    )
    results: list[dict[str, Any]] = []
    errors = 0
    audit_failed = 0
    for pdf_path in pdfs:
        fname = os.path.basename(pdf_path)
        try:
            if args.op == "audit":
                rep = audit_redacted_pdf(pdf_path, terms=args.term or [])
                if not rep["clean"]:
                    audit_failed += 1
                results.append({"file": fname, "ok": rep["clean"], "summary": rep["summary"]})
            elif args.op == "compress":
                out_path = os.path.join(out_dir, fname) if overwrite else unique_path(os.path.join(out_dir, fname))
                with fitz.open(pdf_path) as doc:
                    orig_sz, final_sz, saving = optimize_document(doc, out_path)
                results.append({
                    "file": fname,
                    "ok": True,
                    "out": out_path,
                    "original_bytes": orig_sz,
                    "final_bytes": final_sz,
                    "saving_percent": saving,
                })
            elif args.op == "ocr":
                out_path = os.path.join(out_dir, fname) if overwrite else unique_path(os.path.join(out_dir, fname))
                with fitz.open(pdf_path) as doc:
                    res_doc = ocr_document(doc, language=args.lang, dpi=args.dpi, preprocess=args.preprocess)
                    try:
                        rep = dict(res_doc._editorpdf_ocr_report)
                        save_pdf(res_doc, out_path, garbage=3, deflate=True)
                    finally:
                        res_doc.close()
                results.append({
                    "file": fname,
                    "ok": bool(rep.get("recognized")),
                    "out": out_path,
                    "status": rep.get("status"),
                })
        except Exception as exc:  # noqa: BLE001
            errors += 1
            results.append({"file": fname, "ok": False, "error": str(exc)})

    payload = {"op": args.op, "total": len(pdfs), "errors": errors, "failed_audits": audit_failed, "results": results}
    _emit(payload, args.json, f"Lote {args.op}: {len(pdfs)} archivos, {errors} errores, {audit_failed} auditorías no limpias")
    if errors > 0:
        return 1
    if audit_failed > 0:
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="EditorPDFPortable cli", description="Automatización PDF offline")
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="Inspeccionar estructura, metadatos, firmas y adjuntos")
    p_info.add_argument("pdf")
    p_info.add_argument("--password", default=None)
    p_info.add_argument("--json", action="store_true")
    p_info.set_defaults(func=_cmd_info)

    p_audit = sub.add_parser("audit", help="Auditar rastros de texto censurado, metadatos y adjuntos")
    p_audit.add_argument("pdf")
    p_audit.add_argument("--term", action="append", default=[])
    p_audit.add_argument("--pattern", action="append", default=[])
    p_audit.add_argument("--password", default=None)
    p_audit.add_argument("--json", action="store_true")
    p_audit.set_defaults(func=_cmd_audit)

    p_ocr = sub.add_parser("ocr", help="Aplicar OCR offline a un PDF")
    p_ocr.add_argument("pdf")
    p_ocr.add_argument("--out", required=True)
    p_ocr.add_argument("--lang", default="spa")
    p_ocr.add_argument("--dpi", type=int, default=300)
    p_ocr.add_argument("--preprocess", action="store_true")
    p_ocr.add_argument("--password", default=None)
    p_ocr.add_argument("--json", action="store_true")
    p_ocr.set_defaults(func=_cmd_ocr)

    p_cmp = sub.add_parser("compress", help="Comprimir y optimizar un PDF")
    p_cmp.add_argument("pdf")
    p_cmp.add_argument("--out", required=True)
    p_cmp.add_argument("--quality", type=int, default=80)
    p_cmp.add_argument("--max-dpi", type=int, default=150)
    p_cmp.add_argument("--no-images", action="store_true")
    p_cmp.add_argument("--sanitize", action="store_true")
    p_cmp.add_argument("--password", default=None)
    p_cmp.add_argument("--json", action="store_true")
    p_cmp.set_defaults(func=_cmd_compress)

    p_comb = sub.add_parser("combine", help="Combinar múltiples PDFs e imágenes")
    p_comb.add_argument("inputs", nargs="+")
    p_comb.add_argument("--out", required=True)
    p_comb.add_argument("--mode", default="original", choices=["original", "a4", "letter"])
    p_comb.add_argument("--no-bookmarks", action="store_true")
    p_comb.add_argument("--json", action="store_true")
    p_comb.set_defaults(func=_cmd_combine)

    p_diff = sub.add_parser("compare", help="Comparar dos versiones de un PDF")
    p_diff.add_argument("pdf_a")
    p_diff.add_argument("pdf_b")
    p_diff.add_argument("--password-a", default=None)
    p_diff.add_argument("--password-b", default=None)
    p_diff.add_argument("--visual", action="store_true")
    p_diff.add_argument("--json", action="store_true")
    p_diff.set_defaults(func=_cmd_compare)

    p_batch = sub.add_parser("batch", help="Procesar en lote todos los PDFs de una carpeta")
    p_batch.add_argument("dir")
    p_batch.add_argument("--op", required=True, choices=["ocr", "compress", "audit"])
    p_batch.add_argument("--out-dir", default=None)
    p_batch.add_argument("--lang", default="spa")
    p_batch.add_argument("--dpi", type=int, default=300)
    p_batch.add_argument("--preprocess", action="store_true")
    p_batch.add_argument("--term", action="append", default=[])
    p_batch.add_argument("--overwrite", action="store_true")
    p_batch.add_argument("--json", action="store_true")
    p_batch.set_defaults(func=_cmd_batch)

    return parser


def run_cli(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:  # noqa: BLE001
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
