#!/usr/bin/env zsh
# Older home directories also define the alias before sourcing the system hook.
set -e
alias wtf='noglob wtf'
source src/integrations/shell/geminios.zsh
source src/integrations/shell/geminios.zsh
(( $+functions[wtf] ))
[[ ${aliases[wtf]} == 'noglob wtf' ]]
print '[PASS] Zsh profile loaded twice with legacy aliases'
