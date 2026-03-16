from langchain_openai import ChatOpenAI
from github import Github
import re
from github import Auth

from config import settings


def get_pr_diff(pr_url: str, github_token: str | None = None) -> dict:
    # Парсим repo, owner, номер pr
    match = re.match(r"https://github\.com/(.+)/(.+)/pull/(\d+)", pr_url)
    if not match:
        raise ValueError(f"Неверный формат URL: {pr_url}")

    owner, repo_name, pr_number = match.group(1), match.group(2), int(match.group(3))

    gh = Github(auth=Auth.Token(github_token)) if github_token else Github()

    repo = gh.get_repo(f"{owner}/{repo_name}")
    pr = repo.get_pull(pr_number)

    files = []
    for f in pr.get_files():
        files.append({
            "filename": f.filename,
            "status": f.status,
            "patch": f.patch or "",
        })

    return {
        "title": pr.title,
        "description": pr.body or "",
        "files": files,
    }


def review_file(llm: ChatOpenAI, filename: str, patch: str) -> str:
    """
    Отправляет diff одного файла в LLM и получает ревью.
    """

    # Промпт — это самая важная часть агента.
    # Мы даём модели чёткую роль и структуру ответа.
    prompt = f"""Ты — опытный software engineer, проводишь код-ревью.
    Проверь следующий diff для файла `{filename}`.

    Обрати внимание на:
    - Баги и логические ошибки
    - Проблемы безопасности
    - Проблемы со стилем кода
    - Возможные улучшения

    Если с изменениями всё в порядке, просто напиши "LGTM" (Looks Good To Me).
    Будь кратким — не больше 3-5 пунктов.

    Diff:
    ```
    {patch}
    ```
    """

    response = llm.invoke(prompt)
    return response.content


def review_pr(pr_url: str, github_token: str | None = None) -> None:
    """
    Главная функция: забирает PR, ревьюит каждый файл, печатает результат.
    """

    llm = ChatOpenAI(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        model="qwen3:8b",
        temperature=0.0
    )

    print(f"Fetching PR: {pr_url}")
    pr_data = get_pr_diff(pr_url, github_token)
    print(f"PR: {pr_data['title']}")
    print(f"Files: {len(pr_data['files'])}\n")

    for f in pr_data["files"]:
        # Пропускаем удалённые файлы и пустые патчи
        if f["status"] == "removed" or not f["patch"]:
            print(f"⏭ {f['filename']} — skipped ({f['status']})\n")
            continue

        print(f"🔍 Reviewing {f['filename']}...")
        review = review_file(llm, f["filename"], f["patch"])
        print(review)
        print("-" * 60)


# Запуск
if __name__ == "__main__":
    review_pr("https://github.com/exambot-dev/frontend/pull/2", settings.GITHUB_TOKEN)
