import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict
from dotenv import load_dotenv

load_dotenv()


def enviar_correo_confirmacion(datos_turno: Dict[str, Any]) -> Dict[str, Any]:
    """Envía el correo electrónico de confirmación y recordatorio de cita vía SMTP."""
    smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()

    if (
        not smtp_user
        or not smtp_password
        or "tu_correo" in smtp_user
        or "xxxx" in smtp_password
    ):
        return {
            "ok": False,
            "mensaje": "Credenciales SMTP no configuradas en .env (envío omitido).",
        }

    destinatario = str(datos_turno.get("correo", "")).strip()
    if not destinatario or "@" not in destinatario or "sin-correo@" in destinatario:
        return {
            "ok": False,
            "mensaje": "Correo del paciente no válido (envío omitido).",
        }

    paciente = datos_turno.get("paciente", "Paciente")
    especialidad = datos_turno.get("especialidad", "")
    medico = datos_turno.get("medico", "")
    fecha = datos_turno.get("fecha", "")
    hora = datos_turno.get("hora", "")
    turno_id = datos_turno.get("turno_id", "N/A")

    mensaje = MIMEMultipart("alternative")
    mensaje["Subject"] = f"Confirmación de Turno #{turno_id} - Centro de Salud Integral San Martín"
    mensaje["From"] = f"Centro de Salud San Martín <{smtp_user}>"
    mensaje["To"] = destinatario

    cuerpo_html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #1f2937; line-height: 1.5;">
        <div style="max-width: 560px; margin: auto; border: 1px solid #e5e7eb; border-radius: 8px; padding: 20px;">
          <h2 style="color: #0f766e; margin-top: 0;">Confirmación de Cita Médica</h2>
          <p>Hola <strong>{paciente}</strong>,</p>
          <p>Tu cita ha sido programada automáticamente a través de <strong>MediBot</strong>:</p>
          <table style="width: 100%; border-collapse: collapse; margin: 16px 0;">
            <tr><td style="padding: 6px; font-weight: bold;">Código de turno:</td><td style="padding: 6px;">#{turno_id}</td></tr>
            <tr><td style="padding: 6px; font-weight: bold;">Especialidad:</td><td style="padding: 6px;">{especialidad}</td></tr>
            <tr><td style="padding: 6px; font-weight: bold;">Médico asignado:</td><td style="padding: 6px;">{medico}</td></tr>
            <tr><td style="padding: 6px; font-weight: bold;">Fecha y hora:</td><td style="padding: 6px;">{fecha} a las {hora}</td></tr>
            <tr><td style="padding: 6px; font-weight: bold;">Dirección:</td><td style="padding: 6px;">Av. Grau 1450, Cercado de Lima</td></tr>
          </table>
          <p style="background: #f0fdfa; padding: 10px; border-left: 4px solid #0f766e;">
            <strong>Recordatorio:</strong> Presenta tu DNI físico o digital y acude 15 minutos antes de la hora programada.
          </p>
        </div>
      </body>
    </html>
    """

    mensaje.attach(MIMEText(cuerpo_html, "html", "utf-8"))

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=15) as server:
                server.login(smtp_user, smtp_password)
                server.sendmail(smtp_user, destinatario, mensaje.as_string())
        else:
            with smtplib.SMTP(smtp_server, smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.sendmail(smtp_user, destinatario, mensaje.as_string())
        return {"ok": True, "mensaje": f"Correo enviado a {destinatario}."}
    except Exception as exc:
        return {"ok": False, "mensaje": f"Error al enviar correo SMTP: {exc}"}


if __name__ == "__main__":
    correo_prueba = os.getenv("SMTP_USER", "")
    turno_demo = {
        "turno_id": 101,
        "paciente": "Gonzalo Raya",
        "correo": correo_prueba,
        "especialidad": "Medicina General",
        "medico": "Dr. Carlos Mendoza",
        "fecha": "2026-12-15",
        "hora": "10:00",
    }
    print(enviar_correo_confirmacion(turno_demo))