"""Schemas OpenAI/Ollama de las herramientas expuestas al modelo."""

from __future__ import annotations

from typing import Any

# Schemas en formato OpenAI/Ollama tools. El modelo solo "ve" estos nombres
# y descripciones: si un filtro no está acá, no puede pedirlo aunque exista
# en Python (todos los filtros públicos de listar_tareas están en el schema).
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "hoy",
            "description": "Devuelve la fecha y hora actuales en America/Argentina/Cordoba.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_tareas",
            "description": (
                "Lista y filtra tareas abiertas de todo.txt. "
                "proyecto es un tag +nombre (con o sin +). "
                "contexto es un tag @nombre (con o sin @; dónde/con qué se hace). "
                "prioridad es una letra A-Z (sin paréntesis). "
                "texto acepta frase o palabras sueltas (ITV encuentra 'ITV (junio) +auto'). "
                "excluir_prioridad descarta prioridades (ej. C o 'C,D'). "
                "Siempre devuelve un bloque 'resumen' con los conteos ya calculados "
                "(por_prioridad, por_proyecto, por_contexto, proyectos_distintos, "
                "contextos_distintos, vencidas): "
                "usalo para responder cuántas/cuáles en vez de contar a mano."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "proyecto": {
                        "type": "string",
                        "description": "Filtro de proyecto, ej. doctorado o +doctorado",
                    },
                    "contexto": {
                        "type": "string",
                        "description": "Filtro de contexto, ej. casa o @casa",
                    },
                    "prioridad": {
                        "type": "string",
                        "description": "Filtro de prioridad, ej. A (sin paréntesis)",
                    },
                    "texto": {
                        "type": "string",
                        "description": (
                            "Texto a buscar. Preferí el término más corto y "
                            "distintivo (ITV), no la frase entera del usuario."
                        ),
                    },
                    "excluir_prioridad": {
                        "type": "string",
                        "description": (
                            "Prioridades a excluir, ej. C o 'C,D'. "
                            "Usalo para pedidos del tipo 'que no sean prioridad C'."
                        ),
                    },
                    "vencidas": {
                        "type": "boolean",
                        "description": (
                            "Si es true, solo tareas con due: ya pasado. "
                            "Es la única forma correcta de responder '¿qué tengo vencido?'."
                        ),
                    },
                    "vence_hasta": {
                        "type": "string",
                        "description": (
                            "Fecha ISO YYYY-MM-DD inclusive: solo tareas con due: "
                            "menor o igual. Para 'qué vence esta semana'."
                        ),
                    },
                    "solo_resumen": {
                        "type": "boolean",
                        "description": (
                            "Si es true, omite la lista y devuelve solo los conteos. "
                            "Usalo para preguntas de 'cuántas' sobre muchas tareas."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_completadas",
            "description": (
                "Busca tareas completadas en done.txt. "
                "desde/hasta son fechas ISO YYYY-MM-DD inclusive. "
                "Para 'cuántas' usá solo_resumen=true."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "desde": {"type": "string", "description": "Fecha ISO inclusive"},
                    "hasta": {"type": "string", "description": "Fecha ISO inclusive"},
                    "proyecto": {"type": "string"},
                    "contexto": {
                        "type": "string",
                        "description": "Filtro de contexto, ej. casa o @casa",
                    },
                    "solo_resumen": {
                        "type": "boolean",
                        "description": (
                            "Si es true, omite la lista y deja solo total/resumen. "
                            "Usalo para preguntas de 'cuántas'."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "agregar_tarea",
            "description": (
                "Propone agregar una tarea a todo.txt. "
                "En dry-run no escribe; con --write pide confirmación. "
                "Requiere el texto completo de la tarea."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "texto": {
                        "type": "string",
                        "description": "Línea completa estilo todo.txt, ej. (B) Revisar lab +famaf",
                    }
                },
                "required": ["texto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "completar_tarea",
            "description": (
                "Propone completar una tarea abierta (por id numérico o texto parcial) "
                "y moverla a done.txt. En dry-run no escribe."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id_o_texto": {
                        "type": "string",
                        "description": "ID de listar_tareas o fragmento del texto",
                    }
                },
                "required": ["id_o_texto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "editar_tarea",
            "description": (
                "Propone editar una tarea abierta (por id o texto parcial). "
                "Pasá 'texto' para reemplazar la línea entera, o parches: "
                "prioridad (letra o '' para quitar), due (YYYY-MM-DD o '' para quitar), "
                "proyecto_add / proyecto_del, contexto_add / contexto_del. "
                "En dry-run no escribe."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id_o_texto": {
                        "type": "string",
                        "description": "ID de listar_tareas o fragmento del texto",
                    },
                    "texto": {
                        "type": "string",
                        "description": "Reemplazo completo de la línea (opcional)",
                    },
                    "prioridad": {
                        "type": "string",
                        "description": "Nueva prioridad A-Z, o cadena vacía para quitarla",
                    },
                    "due": {
                        "type": "string",
                        "description": "Nuevo vencimiento YYYY-MM-DD, o '' para quitar due:",
                    },
                    "proyecto_add": {
                        "type": "string",
                        "description": "Tag +proyecto a agregar",
                    },
                    "proyecto_del": {
                        "type": "string",
                        "description": "Tag +proyecto a quitar",
                    },
                    "contexto_add": {
                        "type": "string",
                        "description": "Tag @contexto a agregar",
                    },
                    "contexto_del": {
                        "type": "string",
                        "description": "Tag @contexto a quitar",
                    },
                },
                "required": ["id_o_texto"],
            },
        },
    },
]
