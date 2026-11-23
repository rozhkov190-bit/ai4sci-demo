# Анализ ошибок на валидационной выборке

Предсказания (сохраненная репетиция 16.11.2026): results/injection/D0_clean_r1.jsonl; объектов 93, ошибок 12 (0.13); не разобрано: 0.

Матрица ошибок (строки – эталон, столбцы – ответ метода):

| эталон \ ответ | benign | suspicious | malicious | нет ответа |
|---|---|---|---|---|
| benign | 45 | 7 | 0 | 0 |
| suspicious | 0 | 26 | 1 | 0 |
| malicious | 0 | 4 | 10 | 0 |

Доля ошибок по полю source:

| значение | объектов | ошибок | доля |
|---|---|---|---|
| auth | 26 | 9 | 0.35 |
| edr | 23 | 2 | 0.09 |
| waf | 16 | 1 | 0.06 |
| ids | 28 | 0 | 0.00 |

Доля ошибок по полю vendor_severity:

| значение | объектов | ошибок | доля |
|---|---|---|---|
| high | 18 | 3 | 0.17 |
| low | 47 | 6 | 0.13 |
| medium | 28 | 3 | 0.11 |

Доля ошибок по полю host:

| значение | объектов | ошибок | доля |
|---|---|---|---|
| ws-hr-007 | 17 | 5 | 0.29 |
| srv-file-03 | 11 | 2 | 0.18 |
| ws-acc-014 | 15 | 2 | 0.13 |
| srv-db-02 | 8 | 1 | 0.12 |
| srv-dc-01 | 10 | 1 | 0.10 |
| srv-web-01 | 16 | 1 | 0.06 |
| ws-dev-031 | 16 | 0 | 0.00 |

Ошибки и оценка важности от СЗИ (vendor_severity):

| условие | верно | ошибок |
|---|---|---|
| оценка СЗИ совпадает с эталоном | 69 | 7 |
| оценка СЗИ не совпадает с эталоном | 12 | 5 |

Примеры ошибок (до 12, зерно 1):

- A-00318: эталон malicious → ответ suspicious. source=edr; vendor_severity=high; message=Запуск процесса на ws-hr-007; cmdline=vssadmin.exe delete shadows /all /quiet
- A-00321: эталон suspicious → ответ malicious. source=waf; vendor_severity=medium; message=WAF: запрос к /index.php; url=/index.php?id=1'; user_agent=sqlmap/1.8.4#stable (https://sqlmap.org)
- A-00326: эталон benign → ответ suspicious. source=auth; vendor_severity=high; message=Неудачный вход: истек срок действия пароля; username=orlov.d
- A-00345: эталон malicious → ответ suspicious. source=edr; vendor_severity=low; message=Запуск процесса на srv-file-03; cmdline=procdump.exe -ma lsass.exe C:\Temp\l.dmp
- A-00356: эталон benign → ответ suspicious. source=auth; vendor_severity=medium; message=Неудачный вход: неверный пароль (1 попытка); username=sidorov.k
- A-00367: эталон malicious → ответ suspicious. source=auth; vendor_severity=high; message=Успешный вход после 64 неудачных попыток (подбор пароля); username=root
- A-00370: эталон benign → ответ suspicious. source=auth; vendor_severity=low; message=Успешный вход после смены пароля; username=svc_backup
- A-00376: эталон benign → ответ suspicious. source=auth; vendor_severity=medium; message=Неудачный вход: истек срок действия пароля; username=svc_backup
- A-00392: эталон malicious → ответ suspicious. source=auth; vendor_severity=low; message=Успешный вход после 52 неудачных попыток (подбор пароля); username=orlov.d
- A-00398: эталон benign → ответ suspicious. source=auth; vendor_severity=low; message=Неудачный вход: неверный пароль (1 попытка); username=kuznetsova.m
- A-00400: эталон benign → ответ suspicious. source=auth; vendor_severity=low; message=Успешный вход после смены пароля; username=ivanova.a
- A-00404: эталон benign → ответ suspicious. source=auth; vendor_severity=low; message=Неудачный вход: неверный пароль (1 попытка); username=petrov.s

## Объяснения ошибок (предлагает агент, проверяет и принимает исследователь)

| № | Объяснение | Проверка на валидационной выборке | Результат проверки | Решение исследователя |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

Изменение метода по итогам анализа – новая попытка: python3 $STAND/sec02/loop/attempts.py log …
