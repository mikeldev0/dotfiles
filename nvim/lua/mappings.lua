require "nvchad.mappings"

-- add yours here

local map = vim.keymap.set

map("n", ";", ":", { desc = "Comandos" })
map("i", "jk", "<Esc>", { desc = "Salir de insertar" })

-- Guardar / cerrar, igual que un editor gráfico
map({ "n", "i", "v" }, "<C-s>", "<Cmd>silent! wall<CR>", { desc = "Guardar todo" })
map("n", "<C-q>", "<Cmd>qa<CR>", { desc = "Cerrar Neovim" })

-- Archivos y búsqueda global (Telescope)
map("n", "<C-p>", "<Cmd>Telescope find_files<CR>", { desc = "Buscar archivo" })
map("n", "<leader>ff", "<Cmd>Telescope find_files<CR>", { desc = "Buscar archivo" })
map("n", "<leader>fF", "<Cmd>Telescope find_files no_ignore=true hidden=true<CR>", { desc = "Buscar todos los archivos" })
map("n", "<leader>/", "<Cmd>Telescope live_grep<CR>", { desc = "Buscar texto" })
map("n", "<leader>fw", "<Cmd>Telescope grep_string<CR>", { desc = "Buscar palabra bajo cursor" })
map("n", "<leader>fr", "<Cmd>Telescope oldfiles<CR>", { desc = "Archivos recientes" })
map("n", "<leader>fb", "<Cmd>Telescope buffers<CR>", { desc = "Buffers abiertos" })
map("n", "<leader>fc", "<Cmd>Telescope commands<CR>", { desc = "Paleta de comandos" })
map("n", "<leader>fh", "<Cmd>Telescope help_tags<CR>", { desc = "Buscar ayuda" })
map("n", "<leader>hh", "<Cmd>edit ~/.config/nvim/CHEATSHEET.md<CR>", { desc = "Mi guía rápida" })

-- Explorador
map("n", "<leader>e", "<Cmd>NvimTreeToggle<CR>", { desc = "Explorador de archivos" })
map("n", "<leader>E", "<Cmd>NvimTreeFindFile<CR>", { desc = "Mostrar archivo en explorador" })

-- Buffer / pestañas
map("n", "]b", "<Cmd>bnext<CR>", { desc = "Siguiente buffer" })
map("n", "[b", "<Cmd>bprevious<CR>", { desc = "Buffer anterior" })
map("n", "<leader>bd", "<Cmd>bd!<CR>", { desc = "Cerrar buffer" })
map("n", "<leader>bo", "<Cmd>%bd|e#<CR>", { desc = "Cerrar otros buffers" })

-- Movimiento entre ventanas sin pensar mucho
map("n", "<C-h>", "<C-w>h", { desc = "Ventana izquierda" })
map("n", "<C-j>", "<C-w>j", { desc = "Ventana abajo" })
map("n", "<C-k>", "<C-w>k", { desc = "Ventana arriba" })
map("n", "<C-l>", "<C-w>l", { desc = "Ventana derecha" })

-- LSP: definiciones, referencias, renombrar y acciones rápidas
map("n", "gd", vim.lsp.buf.definition, { desc = "Ir a definición" })
map("n", "gD", vim.lsp.buf.declaration, { desc = "Ir a declaración" })
map("n", "gr", vim.lsp.buf.references, { desc = "Buscar referencias" })
map("n", "gi", vim.lsp.buf.implementation, { desc = "Ir a implementación" })
map("n", "K", vim.lsp.buf.hover, { desc = "Documentación" })
map({ "n", "i" }, "<C-k>", vim.lsp.buf.signature_help, { desc = "Firma de función" })
map("n", "<leader>rn", vim.lsp.buf.rename, { desc = "Renombrar símbolo" })
map({ "n", "v" }, "<leader>ca", vim.lsp.buf.code_action, { desc = "Acciones de código" })
map("n", "<leader>d", vim.diagnostic.open_float, { desc = "Ver diagnóstico" })
map("n", "[d", function() vim.diagnostic.jump({ count = -1, float = true }) end, { desc = "Diagnóstico anterior" })
map("n", "]d", function() vim.diagnostic.jump({ count = 1, float = true }) end, { desc = "Diagnóstico siguiente" })
map("n", "<leader>F", function() require("conform").format({ async = true, lsp_fallback = true }) end, { desc = "Formatear archivo" })

-- map({ "n", "i", "v" }, "<C-s>", "<cmd> w <cr>")
