module.exports = {
  title: "Colibri Discord Bot",
  description: "Bridge between Discord and local Colibri server",
  menu: async (kernel, info) => {
    let installed = info.exists("env")
    let running = info.running("start.json")
    if (running) {
      return [{ icon: "fa-solid fa-spin fa-circle-notch", text: "Running", href: "start.json" }]
    } else if (installed) {
      return [
        { icon: "fa-solid fa-power-off", text: "Start Bot", href: "start.json" },
        { icon: "fa-solid fa-gear", text: "Edit Config", href: "discord_token.env" },
        { icon: "fa-solid fa-rotate", text: "Update", href: "update.json" },
        { icon: "fa-solid fa-plug", text: "Reinstall", href: "install.json" }
      ]
    } else {
      return [{ icon: "fa-solid fa-plug", text: "Install", href: "install.json" }]
    }
  }
}
