THEMES = {
    "claro": ("#f6f4ef", "#dce8e3", "#20464d", "#438c80"),
    "escuro": ("#152126", "#263b40", "#e2efec", "#78c4b6"),
}
GALLERY_COLOURS = {
    "preto": ("Preto", "#111111"),
    "branco": ("Branco", "#FFFFFF"),
    "vermelho": ("Vermelho", "#E53935"),
    "amarelo": ("Amarelo", "#FFD328"),
    "azul": ("Azul", "#2865DA"),
    "verde": ("Verde", "#289450"),
    "rosa": ("Rosa", "#EB68A1"),
    "roxo": ("Roxo", "#793DB7"),
    "laranja": ("Laranja", "#F48A27"),
    "lilas": ("Lilás", "#BD9AE8"),
    "menta": ("Verde-menta", "#A0E3C6"),
    "amarelo_claro": ("Amarelo-claro", "#FFF1AD"),
    "azul_escuro": ("Azul-escuro", "#173468"),
    "azul_claro": ("Azul-claro", "#A8D7F5"),
}

FRAMES = {
    "gradiente": ((32, 99, 111), (69, 161, 146), (214, 161, 94)),
    "lilas": ((118, 74, 154), (173, 129, 213), (228, 193, 235)),
    "dourada": ((153, 93, 39), (232, 174, 84), (247, 219, 152)),
}

VERIFICATION_BLUE = "#0087E8"


def profile_accent(theme, colour):
    selected = GALLERY_COLOURS.get(colour)
    return selected[1] if selected else THEMES[theme][3]
