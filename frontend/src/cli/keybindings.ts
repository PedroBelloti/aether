// Captura de teclas globais do REPL. Hoje só o push-to-talk (Ctrl+Space).
//
// Convive com o readline do REPL: chamamos emitKeypressEvents no mesmo stdin e
// só reagimos à combinação do PTT, ignorando todo o resto (o readline continua
// tratando a digitação normal da linha). Sem TTY (stdin redirecionado), não há
// keypress — aí o fallback `:voice` é o caminho.

import readline from 'node:readline';

// Shape do objeto `key` do evento keypress do readline. Tipamos o mínimo que
// usamos pra não depender de `any`.
interface KeypressKey {
  readonly sequence?: string;
  readonly name?: string;
  readonly ctrl?: boolean;
}

export interface KeybindingOptions {
  readonly onPushToTalk: () => void;
}

// Instala o listener e devolve uma função pra removê-lo (cleanup no shutdown).
export function installKeybindings(opts: KeybindingOptions): () => void {
  const stdin = process.stdin;
  if (!stdin.isTTY) {
    // Sem terminal interativo: PTT por tecla é impossível. `:voice` cobre.
    return () => {};
  }

  readline.emitKeypressEvents(stdin);

  const onKeypress = (str: string | undefined, key: KeypressKey | undefined): void => {
    // Ctrl+Space vem como NUL (\x00) na maioria dos emuladores (Konsole, xterm)
    // e como {name:'space', ctrl:true} em alguns. Cobrimos os dois.
    const isCtrlSpace =
      str === '\x00' ||
      key?.sequence === '\x00' ||
      (key?.ctrl === true && key.name === 'space');
    if (isCtrlSpace) opts.onPushToTalk();
  };

  stdin.on('keypress', onKeypress);
  return () => {
    stdin.off('keypress', onKeypress);
  };
}
