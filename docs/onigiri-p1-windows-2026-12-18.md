# P1 — segunda rodada, com foco no Windows — 18/12/2026

Mudanças na cópia instalada 2.0.4-Tamago. Nenhuma publicação, alteração no
GitHub, abertura do Anki ou execução em Windows. Foram preservadas as mudanças
anteriores presentes na instalação, incluindo as correções da primeira rodada.

## Resultados

### #444 — barras do reviewer ausentes

Confirmado no código do Anki instalado: `BottomWebView.hide_if_allowed()`
chama `hide()`, que solicita altura de 1 pixel; `show()` agenda uma medição da
página após 50 ms. Ambos podem sobrescrever a altura fixa aplicada pelo Onigiri
ao entrar na revisão. Uma animação já iniciada também pode continuar alterando
a geometria depois da aplicação da altura fixa.

Correções:

- Enquanto o Onigiri controla as barras na revisão, solicitações nativas de
  altura respeitam a altura configurada; Zen continua com altura zero.
- Animações anteriores são interrompidas antes de fixar ou restaurar a altura.
- Fora da revisão ou com o controle de barras do Onigiri desligado, o método
  nativo continua sendo chamado com os argumentos originais.
- A instalação é idempotente e tolera hosts sem animação nativa de altura.
- Mudanças de modo nas configurações e o refresh posterior reaplicam também
  a visibilidade das barras, sem depender de uma nova navegação.

Corrigida adicionalmente a otimização de visibilidade: ela consultava
`isVisible()`, que também retorna falso quando um ancestral está oculto. Isso
podia descartar um pedido explícito de ocultação e produzir estado incorreto
quando o ancestral voltasse. Agora usa o estado explícito `isHidden()`, conforme
a [documentação do QWidget](https://doc.qt.io/qt-6/qwidget.html#isHidden).
A interrupção da animação usa
[`QAbstractAnimation.stop()`](https://doc.qt.io/qt-6/qabstractanimation.html#stop).

Limite: os testes confirmam a disputa de altura e o fluxo de atualização,
incluindo um slot nativo de ocultação conectado antes da instalação da proteção.
Não confirmam pintura/composição no Windows nem reproduzem a ausência conjunta
do dock superior. Portanto, o issue ainda requer reteste no sistema afetado.
O filtro alternativo `_new_MainWebView_eventFilter` existe no arquivo, mas não
está instalado na versão inspecionada; ele não foi tratado como causa confirmada.

### #412 e #381 — recuperação do acesso aos baralhos

Antes, uma exceção no renderizador personalizado interrompia o carregamento
sem uma lista alternativa. Agora esse caso tenta renderizar a lista nativa
do Anki com dados novos e barras acessíveis.

Durante a recuperação, não são injetados o CSS, os scripts ou as linhas
personalizadas do dashboard. Os hooks de Kome também respeitam essa condição.
O estado de recuperação permanece ativo durante essa sessão do perfil,
evitando que resultados nativos assíncronos sejam misturados com uma nova
renderização personalizada. Reabrir o perfil ou reiniciar permite tentar o tema
novamente. Atualizações da lista nativa continuam permitidas, inclusive após
falha de uma consulta nativa. A recuperação não é transferida para outra coleção.

Tema, layout, filtros, coleção e progresso salvos não são redefinidos. O erro
original continua sendo enviado ao stderr para diagnóstico. Se o próprio
renderizador nativo ou um hook externo falhar, essa falha não é mascarada.

Limite: isso é uma recuperação para uma falha reproduzida com um renderizador
opcional que lança exceção. Os relatos originais não fornecem dados suficientes
para confirmar que essa é a causa deles. Uma lista vazia por filtro/layout ou
uma dificuldade de descobrir a sidebar não dispara esse caminho de recuperação.

### #348 — área principal sem cliques

Reinspecionados os bloqueios de ponteiro e camadas da home. A correção anterior
do estado residual de editor continua presente. A recuperação nativa acima
também evita depender do dashboard quando a geração dele falha, mas não é uma
correção comprovada para o bloqueio de cliques descrito pelo autor. Não foi
adicionado um override global de cliques que prejudicaria modais e controles.

### #433 — crash após cada cartão

O issue foi consultado novamente e continua sem log, versões ou comentários
novos. Windows permanece uma hipótese do usuário, não uma plataforma confirmada
pelo relato. A instalação já continha a proteção que força opacidade total na
cor de fundo do WebEngine; ela foi preservada e não é uma nova correção desta rodada.

Adicionado `core/webengine_diagnostics.py`, conectado às páginas existentes
principal, superior e inferior. O sinal
[`renderProcessTerminated`](https://doc.qt.io/qtwebengine/qwebenginepage.html#renderProcessTerminated)
do Qt registra apenas encerramentos anormais do renderizador em:

`user_files/diagnostics/webengine.log`

O registro contém horário UTC, superfície, estado, tipo/código de término,
sistema, versões de Python/Anki/Onigiri/Qt/PyQt e flags Focus/Zen. Não coleta
conteúdo de cartões, URLs, nomes de perfil ou de baralhos. O arquivo só é criado
quando há um encerramento anormal. Há rotação a partir de 64 KiB, mantendo uma
cópia anterior (`webengine.log.1`). Ambos os caminhos estão excluídos da
categorização de sincronização do Onigiri/AnkiWeb; não há envio externo.

Limite: um fechamento de todo o processo antes de o Qt emitir o sinal não pode
ser capturado por esse mecanismo. O crash original continua sem causa confirmada;
o diagnóstico serve para obter evidência de um próximo caso, não para afirmar
que o crash foi resolvido.

## Verificação e ativação

- 33 testes isolados novos passaram no Python 3.13 usado pela instalação do Anki.
- Os 16 testes da primeira rodada foram executados novamente e passaram.
- Os testes usam arquivos temporários, mocks e trechos extraídos do código real;
  um teste exercita os métodos nativos de ocultação do Anki sem criar Qt/Anki.
- Cenários anteriores reproduzidos: pedido explícito de ocultação ignorado sob
  ancestral oculto e falha de dashboard sem lista nativa de recuperação.
- Cobertura inclui callbacks tardios de altura, Zen, modo nativo, animação
  destruída, modos ao vivo, recuperação assíncrona, troca de coleção, configurações
  ilegíveis, diagnóstico com plataforma `win32`, rotação e exclusão de sync.
- Sintaxe dos cinco arquivos Python de produção validada. Não foi executada a
  suíte geral nem foi feita validação nativa ou visual no Windows.

Reiniciar o Anki após encerrar o estudo para carregar as alterações. No Windows,
priorizar: manter a revisão aberta além do timer de ocultação, mover o mouse
entre cartão e barras, alternar Focus/Zen nas configurações e verificar acesso
aos baralhos após erro de dashboard. Se houver encerramento do renderizador,
o arquivo de diagnóstico poderá esclarecer o código de falha.

Backup dos quatro arquivos de produção anteriores, relatório anterior, hashes,
scripts e resultados:

`Local backup (not included in the repository)`

Para reverter com o Anki fechado, restaurar somente `__init__.py`,
`rendering/patcher.py`, `core/refresh.py` e `settings_web/side_effects.py` desse
backup e remover o novo `core/webengine_diagnostics.py`. Preservar `user_files`
e as demais alterações anteriores.
