import requests


def send(token: str, chat_id: str, text: str) -> None:
    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
        },  # 超過 4096 字會 400，一週訊息用不到
        timeout=30,
    )
    resp.raise_for_status()
