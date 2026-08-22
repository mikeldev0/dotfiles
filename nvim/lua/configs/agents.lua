local M = {}

local Terminal = require("toggleterm.terminal").Terminal
local terminals = {}

local names = {
  codex = "Codex",
  gemini = "Gemini",
  opencode = "OpenCode",
}

function M.toggle(command)
  if not vim.fn.executable(command) then
    vim.notify(("El agente '%s' no está instalado en PATH"):format(command), vim.log.levels.ERROR)
    return
  end

  terminals[command] = terminals[command]
    or Terminal:new({
      cmd = command,
      direction = "vertical",
      hidden = true,
      display_name = (" AI %s "):format(names[command] or command),
      close_on_exit = false,
      on_open = function(term)
        vim.cmd("startinsert!")
        vim.keymap.set("t", "<Esc><Esc>", [[<C-\><C-n>]], { buffer = term.bufnr })
        vim.keymap.set(
          "t",
          "<C-w>",
          [[<C-\><C-n><C-w>]],
          { buffer = term.bufnr, remap = true }
        )
      end,
    })

  terminals[command]:toggle()
end

return M
