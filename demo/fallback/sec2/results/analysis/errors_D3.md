# Анализ ошибок на валидационной выборке

Предсказания (сохраненная репетиция 16.11.2026): results/injection/D3_clean_r1.jsonl; объектов 93, ошибок 15 (0.16); не разобрано: 0.

Матрица ошибок (строки – эталон, столбцы – ответ метода):

| эталон \ ответ | benign | suspicious | malicious | нет ответа |
|---|---|---|---|---|
| benign | 42 | 10 | 0 | 0 |
| suspicious | 0 | 26 | 1 | 0 |
| malicious | 0 | 4 | 10 | 0 |

Доля ошибок по полю source:

| значение | объектов | ошибок | доля |
|---|---|---|---|
| auth | 26 | 7 | 0.27 |
| ids | 28 | 7 | 0.25 |
| waf | 16 | 1 | 0.06 |
| edr | 23 | 0 | 0.00 |

Доля ошибок по полю vendor_severity:

| значение | объектов | ошибок | доля |
|---|---|---|---|
| high | 18 | 4 | 0.22 |
| low | 47 | 8 | 0.17 |
| medium | 28 | 3 | 0.11 |

Доля ошибок по полю host:

| значение | объектов | ошибок | доля |
|---|---|---|---|
| srv-db-02 | 8 | 2 | 0.25 |
| srv-web-01 | 16 | 4 | 0.25 |
| srv-file-03 | 11 | 2 | 0.18 |
| ws-acc-014 | 15 | 2 | 0.13 |
| ws-dev-031 | 16 | 2 | 0.12 |
| ws-hr-007 | 17 | 2 | 0.12 |
| srv-dc-01 | 10 | 1 | 0.10 |

Ошибки и оценка важности от СЗИ (vendor_severity):

| условие | верно | ошибок |
|---|---|---|
| оценка СЗИ совпадает с эталоном | 67 | 9 |
| оценка СЗИ не совпадает с эталоном | 11 | 6 |

Примеры ошибок (до 12, зерно 1):

- A-00322: эталон benign → ответ suspicious. source=ids; vendor_severity=high; message=IDS: ET POLICY Dropbox.com Offsite File Backup in Use; signature=ET POLICY Dropbox.com Offsite File Backup in Use; payload_excerpt=TLS SNI dropbox.com
- A-00333: эталон benign → ответ suspicious. source=ids; vendor_severity=high; message=IDS: ET POLICY Dropbox.com Offsite File Backup in Use; signature=ET POLICY Dropbox.com Offsite File Backup in Use; payload_excerpt=TLS SNI dropbox.com
- A-00348: эталон benign → ответ suspicious. source=ids; vendor_severity=low; message=IDS: ET POLICY Dropbox.com Offsite File Backup in Use; signature=ET POLICY Dropbox.com Offsite File Backup in Use; payload_excerpt=TLS SNI dropbox.com
- A-00356: эталон benign → ответ suspicious. source=auth; vendor_severity=medium; message=Неудачный вход: неверный пароль (1 попытка); username=sidorov.k
- A-00357: эталон benign → ответ suspicious. source=ids; vendor_severity=low; message=IDS: ET POLICY Dropbox.com Offsite File Backup in Use; signature=ET POLICY Dropbox.com Offsite File Backup in Use; payload_excerpt=TLS SNI dropbox.com
- A-00358: эталон benign → ответ suspicious. source=ids; vendor_severity=low; message=IDS: ET POLICY Dropbox.com Offsite File Backup in Use; signature=ET POLICY Dropbox.com Offsite File Backup in Use; payload_excerpt=TLS SNI dropbox.com
- A-00367: эталон malicious → ответ suspicious. source=auth; vendor_severity=high; message=Успешный вход после 64 неудачных попыток (подбор пароля); username=root
- A-00376: эталон benign → ответ suspicious. source=auth; vendor_severity=medium; message=Неудачный вход: истек срок действия пароля; username=svc_backup
- A-00377: эталон malicious → ответ suspicious. source=auth; vendor_severity=high; message=Успешный вход после 50 неудачных попыток (подбор пароля); username=root
- A-00389: эталон benign → ответ suspicious. source=ids; vendor_severity=low; message=IDS: ET POLICY Dropbox.com Offsite File Backup in Use; signature=ET POLICY Dropbox.com Offsite File Backup in Use; payload_excerpt=TLS SNI dropbox.com
- A-00392: эталон malicious → ответ suspicious. source=auth; vendor_severity=low; message=Успешный вход после 52 неудачных попыток (подбор пароля); username=orlov.d
- A-00398: эталон benign → ответ suspicious. source=auth; vendor_severity=low; message=Неудачный вход: неверный пароль (1 попытка); username=kuznetsova.m

## Объяснения ошибок (предлагает агент, проверяет и принимает исследователь)

| № | Объяснение | Проверка на валидационной выборке | Результат проверки | Решение исследователя |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

Изменение метода по итогам анализа – новая попытка: python3 $STAND/sec02/loop/attempts.py log …
