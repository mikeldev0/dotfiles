return {
  -- Autocompletado más completo: documentación, LSP y snippets
  {
    "stevearc/conform.nvim",
    opts = require "configs.conform",
  },

  {
    "neovim/nvim-lspconfig",
    config = function()
      require "configs.lspconfig"
    end,
  },

  {
    "hrsh7th/nvim-cmp",
    opts = function(_, opts)
      local cmp = require "cmp"
      opts.mapping = vim.tbl_extend("force", opts.mapping or {}, {
        ["<Tab>"] = cmp.mapping(function(fallback)
          if cmp.visible() then
            cmp.select_next_item()
          else
            fallback()
          end
        end, { "i", "s" }),
        ["<S-Tab>"] = cmp.mapping(function(fallback)
          if cmp.visible() then
            cmp.select_prev_item()
          else
            fallback()
          end
        end, { "i", "s" }),
        ["<C-Space>"] = cmp.mapping.complete(),
        ["<C-y>"] = cmp.mapping.confirm { select = true },
      })
      return opts
    end,
  },

  {
    "nvim-treesitter/nvim-treesitter",
    opts = {
      ensure_installed = {
        "bash",
        "css",
        "diff",
        "gitcommit",
        "gitignore",
        "html",
        "javascript",
        "jsdoc",
        "json",
        "jsonc",
        "lua",
        "luadoc",
        "markdown",
        "markdown_inline",
        "python",
        "query",
        "regex",
        "scss",
        "tsx",
        "typescript",
        "vim",
        "vimdoc",
        "yaml",
      },
      incremental_selection = {
        enable = true,
        keymaps = {
          init_selection = "<C-space>",
          node_incremental = "<C-space>",
          scope_incremental = false,
          node_decremental = "<bs>",
        },
      },
    },
  },

  -- Diagnóstico en lista flotante y navegación cómoda
  {
    "folke/trouble.nvim",
    cmd = { "Trouble" },
    keys = {
      { "<leader>xx", "<cmd>Trouble diagnostics toggle<cr>", desc = "Problemas del proyecto" },
      { "<leader>xX", "<cmd>Trouble diagnostics toggle filter.buf=0<cr>", desc = "Problemas del archivo" },
    },
    opts = { use_diagnostic_signs = true },
  },

  -- Integración con lazygit
  {
    "kdheepak/lazygit.nvim",
    cmd = { "LazyGit" },
    dependencies = { "nvim-lua/plenary.nvim" },
    keys = {
      { "<leader>gg", "<cmd>LazyGit<cr>", desc = "Abrir LazyGit" },
    },
  },

  -- Resaltado de palabras bajo el cursor, muy útil para leer código
  {
    "RRethy/vim-illuminate",
    event = { "BufReadPost", "BufNewFile" },
    config = function()
      require("illuminate").configure({
        delay = 120,
        large_file_cutoff = 2000,
        providers = { "lsp", "treesitter", "regex" },
      })
    end,
  },

  -- Agentes IA en un terminal lateral persistente
  {
    "akinsho/toggleterm.nvim",
    version = "*",
    keys = {
      { "<leader>aa", "<cmd>lua require('configs.agents').toggle('opencode')<cr>", desc = "Agente OpenCode lateral" },
      { "<leader>ac", "<cmd>lua require('configs.agents').toggle('codex')<cr>", desc = "Agente Codex lateral" },
      { "<leader>ag", "<cmd>lua require('configs.agents').toggle('gemini')<cr>", desc = "Agente Gemini lateral" },
      { "<C-\\>", "<cmd>ToggleTerm direction=vertical<cr>", desc = "Terminal lateral" },
    },
    opts = {
      size = function(term)
        if term.direction == "vertical" then
          return math.floor(vim.o.columns * 0.40)
        end
        return 16
      end,
      open_mapping = nil,
      hide_numbers = true,
      shade_terminals = false,
      start_in_insert = true,
      insert_mappings = true,
      terminal_mappings = true,
      persist_size = true,
      direction = "vertical",
      close_on_exit = false,
      shell = vim.o.shell,
    },
  },
}
