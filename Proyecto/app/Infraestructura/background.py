"""Procesos independientes para PDF; hilos sólo para operaciones externas."""
from __future__ import annotations

import multiprocessing
import os
import threading
import time
from PySide6.QtCore import QEventLoop, Qt, QThread, Signal
from PySide6.QtWidgets import QProgressDialog


class JobCancelledError(RuntimeError):
    """Se lanza cuando el usuario cancela un trabajo en segundo plano."""


class _Worker(QThread):
    finished_with = Signal(object, object)
    progress = Signal(int, int)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.finished_with.emit(self.fn(), None)
        except Exception as exc:
            self.finished_with.emit(None, exc)


def _dialog(parent, text, *, cancellable: bool = False):
    title = "Procesando PDF"
    low = text.lower()
    if "ocr" in low:
        title = "Reconociendo texto (OCR)"
    elif "comprim" in low:
        title = "Comprimiendo PDF"
    elif "imág" in low or "imag" in low:
        title = "Exportando imágenes"
    cancel_label = "Cancelar" if cancellable else None
    dlg = QProgressDialog(text, cancel_label, 0, 0, parent)
    dlg.setWindowTitle(title)
    dlg.setWindowModality(Qt.ApplicationModal)
    if not cancellable:
        dlg.setCancelButton(None)
    dlg.setMinimumDuration(0)
    dlg.show()
    return dlg


def run_blocking(parent, text: str, fn):
    """Office/escáner: no pasar objetos ni funciones que usen PyMuPDF."""
    dlg = _dialog(parent, text)
    loop = QEventLoop()
    box = {}
    worker = _Worker(fn, parent)

    def done(result, error):
        box.update(result=result, error=error)
        loop.quit()

    worker.finished_with.connect(done)
    worker.start()
    loop.exec()
    worker.wait()
    dlg.close()
    if box.get("error") is not None:
        raise box["error"]
    return box.get("result")


def _pdf_process(conn, operation, raw, password, private_mode, args, kwargs):
    """Entrada serializable de spawn: PyMuPDF corre en el hilo principal hijo."""
    from ..Documentos.document_io import open_pdf, serialize_pdf
    from ..Seguridad import privacy
    from ..Seguridad.privacy import TempManager
    privacy._SESSION_PRIVATE_MODE = private_mode
    doc = None
    try:
        doc = open_pdf(raw, password)
        if operation == "ocr":
            from ..OCR.ocr import ocr_document
            call_kwargs = dict(kwargs)
            if "progress_callback" not in call_kwargs:
                def _report(done: int, total: int) -> bool:
                    try:
                        conn.send(("progress", int(done), int(total)))
                    except Exception:
                        pass
                    return True
                call_kwargs["progress_callback"] = _report
            result_doc = ocr_document(doc, *args, **call_kwargs)
            try:
                result = {"pdf": serialize_pdf(result_doc), "ocr": result_doc._editorpdf_ocr_report}
            finally:
                result_doc.close()
        elif operation == "optimize":
            from ..Documentos.optimizer import optimize_document
            result = optimize_document(doc, *args, **kwargs)
        elif operation == "images":
            from ..Documentos import conversion
            result = conversion.convert_to_images(doc, *args, **kwargs)
        elif operation == "inspect":
            result = {"pid": os.getpid(), "text": "".join(p.get_text() for p in doc),
                      "encryption": doc.metadata.get("encryption"), "private_mode": privacy.is_private_mode()}
        else:
            raise ValueError("Trabajo PDF desconocido.")
        packet = ("done", result, None)
    except Exception as exc:
        packet = ("done", None, f"{type(exc).__name__}: {exc}")
    finally:
        if doc is not None:
            doc.close()
        TempManager.cleanup_all()
        try:
            conn.send(packet)
        finally:
            conn.close()


def run_pdf_job(
    parent,
    text: str,
    operation: str,
    doc,
    *args,
    timeout_seconds: float = 300.0,
    cancellable: bool = True,
    **kwargs,
):
    """Enviar bytes cifrados y parámetros; nunca closures ni objetos Qt."""
    from ..Documentos.document_io import open_pdf, serialize_pdf
    raw = serialize_pdf(doc)
    password = getattr(doc, "_editorpdf_password", None)
    from ..Seguridad.privacy import is_private_mode
    context = multiprocessing.get_context("spawn")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(target=_pdf_process, args=(send, operation, raw, password, is_private_mode(), args, kwargs))
    dlg = _dialog(parent, text, cancellable=cancellable)
    loop = QEventLoop()
    box = {}
    cancel_event = threading.Event()
    deadline = time.monotonic() + max(0.1, float(timeout_seconds))

    def _poll_pipe():
        while True:
            if cancel_event.is_set():
                return ("cancelled", None, "Operación cancelada por el usuario.")
            if time.monotonic() >= deadline:
                return ("timeout", None, f"La operación superó el límite de {int(timeout_seconds)} segundos.")
            try:
                if receive.poll(0.15):
                    packet = receive.recv()
                    if isinstance(packet, tuple) and len(packet) == 3 and packet[0] == "progress":
                        receiver.progress.emit(int(packet[1]), int(packet[2]))
                        continue
                    return packet
            except EOFError:
                return ("done", None, "El proceso PDF terminó sin devolver un resultado completo.")
            if not process.is_alive():
                return ("done", None, "El proceso PDF terminó inesperadamente.")

    receiver = _Worker(_poll_pipe, parent)

    def _on_progress(done: int, total: int):
        if total > 0:
            dlg.setMaximum(total)
            dlg.setValue(min(done, total))

    def _on_cancel():
        cancel_event.set()

    def received(packet, error):
        if error is not None:
            box["kind"] = "error"
            box["error"] = "El proceso PDF terminó sin devolver un resultado completo."
        elif isinstance(packet, tuple) and len(packet) == 3:
            box["kind"], box["result"], box["error"] = packet
        elif isinstance(packet, tuple) and len(packet) == 2:
            box["kind"] = "done"
            box["result"], box["error"] = packet
        else:
            box["kind"] = "error"
            box["error"] = "Respuesta inesperada del proceso PDF."
        loop.quit()

    try:
        if cancellable:
            dlg.canceled.connect(_on_cancel)
        process.start()
        send.close()
        receiver.progress.connect(_on_progress)
        receiver.finished_with.connect(received)
        receiver.start()
        loop.exec()
        kind = box.get("kind")
        if kind == "cancelled":
            raise JobCancelledError(box.get("error") or "Operación cancelada por el usuario.")
        if kind == "timeout":
            raise TimeoutError(box.get("error") or "La operación superó el tiempo límite.")
        if box.get("error"):
            raise RuntimeError(box["error"])
        result = box.get("result")
        if operation == "ocr":
            output = open_pdf(result["pdf"], password)
            output._editorpdf_ocr_report = result["ocr"]
            return output
        return result
    finally:
        cancel_event.set()
        if process.pid is not None:
            if box.get("kind") in ("cancelled", "timeout") and process.is_alive():
                process.terminate()
            process.join(timeout=5)
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
            process.close()
        receiver.wait()
        receive.close()
        send.close()
        dlg.close()
