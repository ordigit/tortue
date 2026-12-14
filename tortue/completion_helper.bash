# Helper de complétion de Tortue : exécuté avec `bash --norc --noprofile`, dans le cwd du shell de l'onglet.
# Entrée : TORTUE_LINE (texte de la ligne jusqu'au curseur). Sortie : un candidat par ligne.
# TORTUE_PATH : mot en cours entre guillemets ou échappé, déjà sans guillemets ; on complète alors des chemins.
shopt -s extglob progcomp 2>/dev/null

if [[ -n ${TORTUE_PATH+x} ]]; then
    read -ra words <<< "$TORTUE_LINE"
    case ${words[0]} in
        cd|pushd|rmdir) compgen -d -- "$TORTUE_PATH" || compgen -f -- "$TORTUE_PATH" ;;  # comme sans guillemets
        *) compgen -f -- "$TORTUE_PATH" ;;
    esac
    exit 0
fi
if [[ -r /usr/share/bash-completion/bash_completion ]]; then
    . /usr/share/bash-completion/bash_completion 2>/dev/null
fi

line=$TORTUE_LINE
COMP_LINE=$line
COMP_POINT=${#line}
COMP_TYPE=9
COMP_KEY=9
read -ra COMP_WORDS <<< "$line"
if [[ -z $line || $line == *[[:space:]] ]]; then
    COMP_WORDS+=("")
fi
COMP_CWORD=$(( ${#COMP_WORDS[@]} - 1 ))
cur=${COMP_WORDS[COMP_CWORD]}
COMPREPLY=()

if (( COMP_CWORD == 0 )); then
    if [[ $cur == */* ]]; then
        mapfile -t COMPREPLY < <(compgen -f -- "$cur")
    else
        mapfile -t COMPREPLY < <(compgen -abck -- "$cur" | sort -u)
    fi
else
    cmd=${COMP_WORDS[0]}
    prev=${COMP_WORDS[COMP_CWORD-1]}
    if ! complete -p "$cmd" &>/dev/null; then
        if declare -F _comp_load >/dev/null; then
            _comp_load "$cmd" 2>/dev/null
        elif declare -F __load_completion >/dev/null; then
            __load_completion "$cmd" 2>/dev/null
        fi
    fi
    spec=$(complete -p "$cmd" 2>/dev/null)
    if [[ $spec =~ -F\ ([^ ]+) ]]; then
        "${BASH_REMATCH[1]}" "$cmd" "$cur" "$prev" </dev/null 2>/dev/null
    elif [[ -n $spec ]]; then
        opts=${spec#complete }
        opts=${opts% *}
        mapfile -t COMPREPLY < <(eval "compgen $opts -- \"\$cur\"" 2>/dev/null)
    fi
    if (( ${#COMPREPLY[@]} == 0 )); then
        mapfile -t COMPREPLY < <(compgen -f -- "$cur")
    fi
fi

printf '%s\n' "${COMPREPLY[@]}"
