# Загрузка переменных из .env репозитория курса в окружение оболочки.
# Подключается из ~/.bashrc (postCreate.sh). Пустые значения пропускаются,
# уже заданные переменные (например, секреты Codespaces) пустыми не перекрываются.
_ai4sci_envfile="${AI4SCI_ENV:-$STAND/../.env}"
if [ -f "$_ai4sci_envfile" ]; then
  while IFS= read -r _l || [ -n "$_l" ]; do
    _l="${_l%$'\r'}"
    case "$_l" in ''|\#*) continue ;; esac
    _k="${_l%%=*}"; _v="${_l#*=}"
    if [ -n "$_v" ] && [ "$_k" != "$_l" ] && [[ "$_k" =~ ^[a-zA-Z_][a-zA-Z0-9_]*$ ]]; then
      [ -n "${!_k:-}" ] || export "$_k=$_v"
    fi
  done < "$_ai4sci_envfile"
fi
unset _l _k _v _ai4sci_envfile
