@echo off
cd /d "%~dp0"
where git || goto fail
where gh || goto fail
gh auth status || gh auth login --web --git-protocol https || goto fail
gh auth setup-git || goto fail
git init -b main || goto fail
git add .env.example .gitignore *.py *.ui *.qss *.bat requirements.txt README.md database.rules.json hcmute.png preview.png || goto fail
git commit -m "SmartNest HCMUTE - PyQt5 IoT dashboard" || goto fail
gh repo create SmartNest-HCMUTE --private --source=. --remote=origin --push || goto fail
gh repo view --web
pause
exit /b 0
:fail
echo Check Git, GitHub CLI, Git author name and email, and repository name.
pause
