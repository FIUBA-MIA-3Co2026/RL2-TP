# Aprendizaje por Refuerzo II — resumen de la materia

13/11/2026 · Copia local del doc [Aprendizaje por Refuerzo II — resumen de la materia](https://claude.ai/artifact/CGHbgNgEM3TyiKdcvQ6yYh)

## Cómo usar este resumen

Este resumen cubre lo dado hasta la clase sincrónica 4 de 8 (12/11/2026): TRPO, PPO, RLHF con GRPO y las dos partes de MARL. Cada afirmación lleva entre corchetes la fuente y el minuto o la página donde verificarla. Los temas que todavía no se dieron (algoritmos MARL, TD3, SAC, aprendizaje por imitación) se resumen desde las diapositivas de `docs/`.

| Código | Fuente | Dónde está | Cómo se cita |
| --- | --- | --- | --- |
| V01–V19 | Videos grabados (19, 3 h 07 min) | `cursada/transcripts/<video>.txt`, índice en `cursada/INDICE.md` | [V06 03:20] = video 06, minuto 03:20 |
| S1–S4 | Clases sincrónicas: S1 22/10, S2 29/10, S3 05/11 y S4 12/11/2026 | `Transcripts clase sync/` (notas y transcripción de Gemini) | [S1 00:45:59] = clase 1, hora:min:s |
| C01, C02, C03, C03b | Diapositivas de esta cursada: TRPO-PPO, RLHF, MARL parte 1, MARL parte 2 | `cursada/uba-2026-mia-ar2-*.pdf` | [C01 p. 5] = página del PDF |
| D00–D11 | Diapositivas de la edición anterior, con otra numeración: presentación, actor-crítico, DDPG, TRPO-PPO, RLHF, MARL 1 y 2, algoritmos MARL, TD3, SAC, imitación | `docs/uba-2026-mia-ar2-*.pdf` | [D08 p. 12] |
| PR, DP | Programa de la materia (2025) y consigna del desafío | `docs/programa-ar2-uba.pdf`, `cursada/uba-2026-mia-ar2-dp.pdf` | [PR p. 2], [DP] |

Las transcripciones son automáticas y confunden términos técnicos; donde importa, el resumen da el término correcto. Las más frecuentes:

- En los videos: "RPO" es TRPO; "INSTRACT-GPT" es InstructGPT; "apreciado por los profesionales" es aprendizaje por refuerzo.
- En las notas de Gemini, "lse posgrados" es la cuenta de la sala, no un orador: habla el docente, Miguel Augusto Azar [C01 p. 1]. Además, "Ikibel" es IQL, "Factor Critic" es Soft Actor-Critic y "Fitrest" es Phi-3.
- En ambas, las cifras en inglés aparecen mal traducidas: "1.3 millones de parámetros" son 1.300 millones (1.3B) y "671 billones" son 671 mil millones (671B).

## Panorama de la materia

AR2 retoma el gradiente de política de RL1 y lo lleva a cuatro frentes: controlar el tamaño del paso (TRPO, PPO), alinear LLMs (RLHF, GRPO), múltiples agentes (MARL) y control continuo e imitación (DDPG, TD3, SAC, IL) [PR p. 2–3; S1 00:10:38]. El programa oficial de 2025 lista esos contenidos mínimos; el cronograma de esta cursada pone TRPO y PPO primero, luego RLHF, unas dos clases y media de MARL, y después TD3, SAC e imitación adversaria (GAIL) si alcanza el tiempo [S1 00:12:18, 00:15:38].

| Clase | Fecha | Qué se dio | Videos del tema |
| --- | --- | --- | --- |
| S1 | 22/10/2026 | Presentación, TRPO, PPO, PPO en el Unitree Go2, pipeline de RLHF, desafío | V01–V05 |
| S2 | 29/10/2026 | RLHF: pasos, métricas, InstructGPT, RLAIF, DPO; DeepSeek R1 y GRPO; práctica con Phi-3 | V05–V09 |
| S3 | 05/11/2026 | MARL: práctica de cajas en Colab, arquitecturas, IQL, IPPO, MAPPO, RLlib y PettingZoo, juegos de Markov y extensivos, fútbol | V10–V13 |
| S4 | 12/11/2026 | Teoría de juegos, Nash, dilema del prisionero, Dec-POMDP, Pareto, comportamiento competitivo y mixto, paper MARLadona, TP único | V14–V19 |

*PPO es la pieza que más se reutiliza en AR2: linaje de los algoritmos (lo dado arriba, lo pendiente abajo).*

```mermaid
flowchart LR
  subgraph A["Gradiente de política on-policy (clases 1 a 3)"]
    R["REINFORCE y A2C<br/>gradiente + ventaja"] --> T["TRPO (2015)<br/>paso con KL ≤ δ"] --> P["PPO (2017)<br/>ratio recortado"]
    P --> L["RLHF, RLOO y GRPO<br/>alinean LLMs (clase 2)"]
    P --> M["IPPO y MAPPO<br/>un PPO por agente"]
    P --> G["GAIL (pendiente)<br/>el generador usa PPO"]
  end
  subgraph B["Control continuo off-policy (pendiente) · TP: brazo con PPO, SAC o TD3"]
    D["DDPG (2016)<br/>actor determinista"] --> T3["TD3 (2018)<br/>dos críticos"]
    S["SAC (2018)<br/>máxima entropía"]
  end
  subgraph C["MARL basado en valor (próxima clase) · TP: fútbol con IQL, VDN o QMIX"]
    Q["Q-learning (RL1)<br/>una tabla Q"] --> I["IQL (1993)<br/>una Q por agente"] --> V["VDN y QMIX<br/>suman o mezclan Q"]
  end
  R -->|actor-crítico determinista| D
  style P stroke-width:3px
```

La fila de arriba es lo que ya se dio: de REINFORCE a PPO, y PPO reutilizado en LLMs, en MARL y en imitación. Las dos franjas de abajo son lo que falta del cronograma y dónde encaja cada opción del TP.

El hilo que une todo es una sola familia de algoritmos:

- **Libres de modelo.** Casi todo lo visto en RL1 y AR2 es *model-free*: el agente no conoce la probabilidad de transición P y aprende por prueba y error. La rama *model-based* (iteración de valor, y hoy los *world models* que impulsa LeCun para robótica) planifica porque conoce o infiere P [S4 00:28:14, 00:32:51, 00:38:29].
- **Del gradiente de política a PPO.** TRPO y PPO salen casi directamente de REINFORCE, toman la ventaja del actor-crítico y el muestreo por importancia de Monte Carlo; en el diagrama de clasificación de la materia son los dos nodos nuevos [V01 00:43, 20:31; S1 00:30:00; C01 p. 2–3].
- **PPO como pieza reutilizable.** El mismo PPO afina LLMs en RLHF, se simplifica en GRPO (sin crítico) y se multiplica por agente en IPPO y MAPPO [C01 p. 36, 42; S2 02:05:15; S3 01:04:26].
- **Modalidad.** Videos asincrónicos con diapositivas y autoevaluaciones opcionales; las clases sincrónicas repasan y agregan material que no está en los videos [S1 00:18:50, 00:26:41; S4 00:28:14].
- **Bibliografía.** Sutton y Barto (2018) para la base y Plaat, *Deep Reinforcement Learning* (2022), el libro que el docente destaca; los papers de cada tema están al final de cada PDF [PR p. 3–4; S1 00:28:23].

## Bases: gradiente de política y actor-crítico

Todo AR2 parte de mover los pesos θ de la política en la dirección que sube el retorno esperado J, con un crítico que reduce la varianza informando la ventaja de cada acción [C01 p. 4; V01 01:05]. La regla de actualización de REINFORCE y A2C es:

```latex
\theta_{t+1} = \theta_t + \alpha \, \nabla_\theta J(\theta_t), \qquad \nabla_\theta J = \mathbb{E}\left[\nabla_\theta \log \pi_\theta(a_t \mid s_t)\, \hat{A}_t\right]
```

Con un optimizador de primer orden (SGD, Adam, RMSProp) solo se usa la pendiente local: si α es grande el paso salta el óptimo y oscila, y si es chico el aprendizaje es lento. Ese es el problema que motiva TRPO y PPO [C01 p. 4; V01 01:23–02:04; S1 00:32:19].

**La ventaja.** A(s, a) dice cuánto mejor fue la acción tomada que lo esperado en ese estado: positiva, negativa o nula. El crítico se la comunica al actor en lugar de la recompensa [C01 p. 13; V01 05:36–06:08]. La materia vio tres formas de calcularla [C01 p. 14; V01 14:49–18:11; S1 00:50:22]:

| Forma | Cálculo | De dónde viene |
| --- | --- | --- |
| Dueling | Q(s, a) = V(s) + A(s, a), o sea A = Q − V | Dueling DQN (RL1) y A3C [D01 p. 5–6] |
| Diferencia temporal | Aₜ = rₜ + γV(sₜ₊₁) − V(sₜ) | TD(0) |
| GAE | suma de los δ descontados por (γλ)ˡ | Schulman et al. 2016, usada por TRPO y PPO |

```latex
\hat{A}_t^{\mathrm{GAE}(\gamma,\lambda)} = \sum_{l=0}^{\infty} (\gamma\lambda)^l \, \delta_{t+l}, \qquad \delta_t = r_t + \gamma V(s_{t+1}) - V(s_t)
```

Con λ = 1, GAE es Monte Carlo: bajo sesgo y alta varianza. Con λ = 0 es TD(0): baja varianza y más sesgo. Lo típico es λ = 0,95, cerca de Monte Carlo [D01 p. 18; S1 00:53:22]. Ojo: C01 p. 14 y V01 17:04 dicen que con λ = 0 hay "bajo sesgo, alta varianza"; es al revés.

**A2C y A3C** son los actor-críticos con ventaja de la edición anterior [D01]:

- **A3C** (Mnih et al., 2016) reemplaza el replay buffer por varios *workers* en paralelo y asíncronos. Cada uno calcula A = Σγr − V(s) con su crítico local y envía gradientes a una red global [D01 p. 3–9].
- **Problemas de A3C.** Los gradientes se pisan por la asincronía y hoy está en desuso; RLlib lo quitó con Ray 2.0 [D01 p. 10].
- **A2C** es la versión síncrona: los workers corren n pasos, se sincronizan y recién ahí se actualiza la red global [D01 p. 11].
- **Pérdida total** de A2C, la misma forma que usará PPO [D01 p. 12–14]:

```latex
L = -\log \pi_\theta(a_t \mid s_t)\,\hat{A}_t \; + \; c_1\,(R_t - V_\phi(s_t))^2 \; - \; c_2\,H(\pi_\theta), \qquad H(\pi) = -\sum_a \pi(a \mid s)\log \pi(a \mid s)
```

El signo menos aparece porque se quiere subir J pero los optimizadores bajan la pérdida. Los valores típicos son c₁ = 0,5 para el crítico y c₂ = 0,01 para la entropía, que fuerza exploración. `max_grad_norm` = 0,5 reescala el gradiente cuando su norma L2 supera ese valor [D01 p. 14, 19].

**Muestreo por importancia.** Es el puente con TRPO: el cociente πθ(a|s) / πθ\_old(a|s) permite evaluar una política nueva con datos juntados por la vieja. Se vio en RL1 con Monte Carlo off-policy [C01 p. 17; V01 20:31].

## TRPO: optimización por región de confianza

TRPO (Schulman et al., 2015) maximiza un objetivo sustituto sujeto a que la nueva política no se aleje de la anterior más que δ en divergencia KL. Lo resuelve con un método de segundo orden, el gradiente conjugado, y no con Adam [C01 p. 9, 21–22; V01 04:28; S1 00:37:01].

**Analogía.** Un alpinista aprendiz (el actor) avanza por la montaña con precipicios (el entorno) y un guía experimentado (el crítico) evalúa cada paso. Con gradiente de política común, un paso grande lo tira al precipicio y uno chico lo hace aprender lento. TRPO dibuja un círculo, la región de confianza, del que el paso no puede salir [C01 p. 5–8; V01 03:00–04:28; S1 00:33:45].

**Arquitectura y pasos** [C01 p. 10–11; V01 04:52–14:04; S1 00:38:15, 00:45:59]:

1. El actor junta un lote de trayectorias (s, a, r, s') con su política actual πₖ.
2. El crítico calcula los retornos y la ventaja Â de cada par estado-acción, en general con GAE. El crítico sí se entrena con Adam, como siempre.
3. Se arma el objetivo sustituto L(θ).
4. Se maximiza L sin salir de la región de confianza (KL ≤ δ), con gradiente conjugado.
5. Se actualizan los pesos del actor y se repite.

**Objetivo sustituto.** En vez del J de REINFORCE, que necesita las recompensas de la política nueva, TRPO estima la mejora con los datos de la vieja usando el cociente de muestreo por importancia [C01 p. 16–18; V01 18:34–21:37; S1 00:54:54]:

```latex
L(\theta) = \mathbb{E}_t\!\left[ r_t(\theta)\, \hat{A}_t \right], \qquad r_t(\theta) = \frac{\pi_\theta(a_t \mid s_t)}{\pi_{\theta_{\text{old}}}(a_t \mid s_t)}
```

Si rₜ > 1 la nueva política hace más probable esa acción; multiplicado por una ventaja positiva, L sube. Precisión: en V01 18:58 y 21:09 el docente dice que una de las dos políticas es "la del crítico". En el paper las dos son del actor: π\_old es la que juntó los datos y πθ la candidata. El crítico solo aporta V y Â.

**La restricción y el paso** [C01 p. 20–23; V01 21:37–24:43; S1 00:43:00, 01:00:24]:

```latex
\max_\theta \; L(\theta) \quad \text{s.a.} \quad \bar{D}_{KL}(\pi_{\theta_{\text{old}}} \,\|\, \pi_\theta) \le \delta, \qquad \bar{D}_{KL} \approx \tfrac{1}{2}\, \Delta\theta^{\top} F \, \Delta\theta
```

F es la matriz de información de Fisher, una aproximación al hessiano de la KL. El docente la describe como una "red de pesca" que pondera cuánto puede moverse cada peso [V01 24:18]. Con g = ∇L, se busca la dirección x que resuelve F x = g. Invertir F es carísimo, así que el gradiente conjugado aproxima x usando solo productos hessiano-vector, y después se escala el paso para que la KL quede justo en δ [C01 p. 23]:

```latex
\Delta\theta = \sqrt{\frac{2\delta}{x^{\top} F x}}\; x, \qquad x \approx F^{-1} g
```

El paper agrega una búsqueda lineal que achica el paso si la KL o L no cumplen; eso no está en las diapositivas.

**Limitaciones.** Es difícil de implementar, caro de computar (gradiente conjugado y productos hessiano-vector en cada actualización) y quedó sobre todo en la investigación. El docente dice que "no hay bibliotecas" con TRPO [C01 p. 24; V01 02:43, 25:10; S1 01:03:18–01:04:43]. Hay al menos una: `sb3-contrib` lo incluye, aunque casi no se usa frente a PPO.

## PPO: optimización de políticas próximas

PPO (Schulman et al., OpenAI, 2017) conserva la idea de TRPO de no alejarse de la política vieja, pero reemplaza la restricción KL y el gradiente conjugado por un recorte del cociente rₜ. Con eso vuelve a Adam o SGD comunes y se convierte en el algoritmo más usado en la práctica [C01 p. 26–28, 33; V02 00:00–01:51; S1 01:06:12–01:07:39].

**Variantes.** El paper probó PPO-Penalty, con la KL como penalización adaptativa, y PPO-Clip, con el objetivo recortado. Clip funcionó igual o mejor y es más simple, y es el que usan las bibliotecas [C01 p. 27; V02 00:25–01:01].

**Por qué recortar.** Si una acción tenía probabilidad 0,0001 con la política vieja y 0,4 con la nueva, rₜ = 4000. Multiplicado por la ventaja da un valor que la red no maneja bien. Como las dos políticas no deberían diferir mucho, rₜ debería estar cerca de 1 [C01 p. 29–30; V02 01:51–03:09; S1 01:09:13].

```latex
L^{CLIP}(\theta) = \mathbb{E}_t\!\left[ \min\!\left( r_t(\theta)\,\hat{A}_t,\; \operatorname{clip}\!\left(r_t(\theta),\, 1-\varepsilon,\, 1+\varepsilon\right)\hat{A}_t \right) \right]
```

Con ε = 0,3, un cociente fuera de [0,7; 1,3] se lleva al borde; dentro se deja como está [C01 p. 31; V02 03:31–04:18; S1 01:10:48]. El `min` hace que el recorte actúe solo cuando favorece a la política nueva:

- Si Â > 0, no hay ganancia por subir rₜ más allá de 1 + ε.
- Si Â < 0, no hay ganancia por bajarlo más allá de 1 − ε.
- Si el cambio empeora L, el `min` toma el término sin recortar y el gradiente lo corrige.

Este detalle del `min` no se desarrolla en las clases, pero es la razón de que el recorte sea "pesimista".

**Pérdida total.** Es la misma estructura del actor-crítico con ventaja, con L^CLIP en lugar de −log π · Â [C01 p. 32; V02 04:37–05:16; S1 01:13:47]:

```latex
L^{total} = -L^{CLIP} + c_1\,(V(s_t) - R_t)^2 - c_2\,H(\pi_\theta)
```

|  | TRPO | PPO |
| --- | --- | --- |
| Cómo limita el paso | Restricción KL ≤ δ | Recorte del cociente a [1−ε, 1+ε] |
| Optimizador | Segundo orden (gradiente conjugado) | Primer orden (Adam, SGD) |
| Costo | Alto (productos hessiano-vector) | Bajo |
| Uso | Papers teóricos, cuando se necesitan garantías fuertes | Estándar en la práctica |

Fuente de la tabla: [C01 p. 33; V02 05:16–06:29].

**Ejemplo: BipedalWalker-v3 con Stable-Baselines3.** Se usa la versión 3 porque tiene acciones continuas. Los parámetros son los mismos en el ejemplo del repo y en el Go2 [C01 p. 34–35; V03 00:20–02:06; S1 01:16:56; código en `src/ppo/bipedal_walker_v3/ppo_gymnasium_sb3_01.py`]:

| Parámetro SB3 | Valor | Qué controla |
| --- | --- | --- |
| `n_steps` | 2048 | Pasos que junta el actor antes de cada actualización |
| `batch_size` | 64 | Tamaño del minilote |
| `n_epochs` | 10 | Pasadas de optimización de L sobre cada lote |
| `gamma` | 0,99 | Descuento |
| `gae_lambda` | 0,95 | λ de GAE |
| `clip_range` | 0,2 (0,3 en la diapositiva) | ε del recorte |
| `ent_coef` | 0 en BipedalWalker, 0,01 en Go2 | c₂, exploración |
| `max_grad_norm` | 0,5 | Reescala el gradiente si su norma L2 lo supera [D01 p. 19] |
| `learning_rate` | 3e-4 | Adam |

La semilla se varía para comprobar que el resultado no dependa de ella [V03 01:40–02:06]. Usos de PPO: robótica, ajuste fino de LLMs, recomendadores, drones, vehículos autónomos y diseño de circuitos [C01 p. 36; V03 02:06–02:43].

**Ejemplo real: el cuadrúpedo Unitree Go2 (2023).** El robot tiene 12 articulaciones, tres por pata [C01 p. 37–41; V04; S1 01:23:20–01:56:38]:

1. **Entrenar** en Colab con GPU T4. Con 1 o 3 millones de pasos se cae; camina bien desde unos 10 millones [V04 01:31–01:48].
2. **Descargar** dos archivos: el `.zip` con los pesos de la política y el `.pkl` con la normalización (`VecNormalize`).
3. **Evaluar** localmente con `evaluate.py`, que genera un MP4.

En clase se describieron 18 estados: 12 articulares y 6 corporales con las velocidades lineales y angulares de la IMU [S1 01:40:56]. El notebook usa 34: posiciones articulares, velocidades y orientación en cuaternión. La recompensa es la velocidad hacia adelante menos penalizaciones por energía, altura y orientación [`src/ppo/robot_unitree_go2/unitree_go2_ppo_colab_v4.1.ipynb`].

**Pasar a un robot real (sim-to-real).** Los pesos del simulador no sirven directo; hay cuatro pasos [C01 p. 41; V04 02:28–07:07; S1 01:56:38, 02:02:25]:

1. Reentrenar con *domain randomization*: variar masa, fricción del suelo, retardo de actuadores y ruido de sensores.
2. Exportar la red a la Jetson Nano, que hace la inferencia. La otra placa del robot controla los motores.
3. Adaptar las observaciones a los encoders de las articulaciones y a la IMU.
4. Hacer control de frecuencia: la red tiene que responder en 20 ms o menos para que el robot funcione en tiempo real. Los drones toleran más.

## RLHF y alineación de LLMs

RLHF (Ouyang et al., OpenAI, 2022) afina un LLM ya preentrenado en tres pasos: ajuste supervisado (SFT), modelo de recompensa (RM) entrenado con rankings humanos y PPO contra ese RM. El resultado es InstructGPT, base de las primeras versiones de ChatGPT [C02 p. 5–11; V05 00:45–02:52; V06 02:11–14:38; S2 00:15:50–00:26:29].

**El problema.** Un modelo que solo predice el siguiente token está "crudo": se desvía, inventa y da respuestas problemáticas. Alinearlo significa que sea útil, honesto (que no fabrique información) e inofensivo [C02 p. 2–4; V06 01:06–03:23; S2 00:10:34–00:15:50].

**Los tres pasos** [C02 p. 6–10; V06 03:47–13:47; S2 00:17:37–00:22:00]:

1. **SFT.** Etiquetadores humanos escriben la respuesta ideal a prompts reales ("explica el alunizaje en forma simple") y con eso se ajusta GPT-3 por aprendizaje supervisado. Es el paso más caro [V06 04:13–05:05; S1 02:09:45].
2. **Modelo de recompensa.** El modelo SFT genera varias respuestas por prompt (en clase, "tres, cuatro, cinco"; el paper usa de 4 a 9), y otros humanos las ordenan de mejor a peor ("D > C > A = B"). Con esos rankings se entrena una red aparte, más chica, que predice el puntaje que le daría un humano [V06 05:27–08:40; S2 00:19:04, 00:25:05].
3. **PPO.** El LLM es el agente y genera la respuesta token a token; el RM hace de entorno y da la recompensa rₖ al final. PPO ajusta los pesos para maximizarla "cuidando que los cambios no sean muy bruscos" [C01 p. 42; C02 p. 9; V05 02:26–02:52; S1 02:11:18].

El paper formaliza dos detalles que las clases no desarrollan. El RM se entrena por pares con la pérdida de Bradley-Terry (yᵤ es la respuesta preferida). La recompensa de PPO incluye una penalización KL contra el modelo SFT para que no se aleje del lenguaje natural:

```latex
\mathcal{L}_{RM} = -\log \sigma\big(r_\phi(x, y_w) - r_\phi(x, y_l)\big), \qquad R(x, y) = r_\phi(x, y) - \beta \, \log \frac{\pi^{RL}(y \mid x)}{\pi^{SFT}(y \mid x)}
```

**Métricas del paper** [C02 p. 12–19; V07; S2 00:27:52–00:42:08]:

| Métrica | Qué mide | Ejemplo de clase |
| --- | --- | --- |
| Alucinación | Información inventada pero plausible. Factual (fechas, hechos) o textual (citas y referencias falsas) | "El Everest está en África" [V07 00:00] |
| Toxicidad | Texto ofensivo, violento o discriminatorio, heredado de datos contaminados | [V07 00:40] |
| Sesgo (*bias*) | Preferencias o estereotipos sistemáticos | "Criptomonedas = estafa" [V07 01:01] |
| *Alignment tax* | Desempeño que se pierde al alinear | Un modelo alineado evita preguntas médicas [V07 02:12] |
| Winogender | Asociación de género con profesiones | "El médico habló con la paciente porque ella…" [V07 03:49] |
| CrowS-Pairs | Pares de frases que difieren solo en un grupo | Caniche toy vs. mestizo [V07 05:29] |
| SQuAD | Comprensión lectora con la respuesta en el texto | Premios Nobel de Marie Curie [V07 06:36] |
| DROP | Razonamiento discreto y aritmético sobre el texto | Las manzanas de Juan [V07 07:53] |

**Resultados de InstructGPT** [C02 p. 20–22; V08; S2 00:43:31]:

- Los evaluadores humanos prefirieron sus respuestas a las de GPT-3.
- InstructGPT de 1.300 millones de parámetros alució menos que GPT-3 de 175.000 millones. La diapositiva y las notas dicen "1.3 millones".
- Generó 25 % menos respuestas tóxicas.
- No mejoró el sesgo según Winogender y CrowS-Pairs.
- Pagó un *alignment tax* en SQuAD y DROP. Se mitigó en parte con **PPO-ptx**, que mezcla en PPO datos del preentrenamiento.

**Ejemplo de la cursada: RLOO con GPT-2.** En lugar de PPO usa RLOO (REINFORCE *leave-one-out*) sobre el dataset HH-RLHF de Anthropic, que tiene pares `chosen` y `rejected` [C02 p. 23–26; S2 00:47:02–00:50:15; `src/rlhf/RLHF_RLOO_Completo_v2_2.ipynb`]. Para cada prompt se generan k respuestas, y la línea de base de cada una es el promedio de las recompensas de las otras k − 1. Así no hace falta crítico:

```latex
\hat{A}_i = r_i - \frac{1}{k-1}\sum_{j \ne i} r_j
```

El notebook hace SFT de GPT-2 con 3000 ejemplos, entrena un RM con 4000 pares y corre RLOO con k = 4 y β = 0,05. En clase se remarcó que el modelo tiene que ver también las respuestas rechazadas: entrenado solo con las buenas, se estanca [S2 00:50:15].

**Variantes de RLHF**:

- **RLAIF** (Anthropic, *Constitutional AI*, 2022). Un LLM gigante hace de juez y reemplaza a los humanos de los pasos 1 y 2. Genera un dataset sintético de preferencias con el que se entrena un modelo más chico y desplegable, algo parecido a una destilación [C02 p. 27–28; V09; S2 00:51:47].
- **DPO** (Rafailov et al., 2023). Optimiza las preferencias directamente, sin RM ni PPO, y es más estable y eficiente [C02 p. 29; S2 00:53:27]. El docente lo asocia con las interfaces que piden elegir entre dos respuestas. Su pérdida, del paper, es:

```latex
\mathcal{L}_{DPO} = -\log \sigma\!\left(\beta \log \frac{\pi_\theta(y_w \mid x)}{\pi_{ref}(y_w \mid x)} - \beta \log \frac{\pi_\theta(y_l \mid x)}{\pi_{ref}(y_l \mid x)}\right)
```

- **Taxonomía de la diapositiva resumen** [C02 p. 33]:
  - Con RM y bucle de RL: PPO, RLOO.
  - Directos desde las preferencias: DPO, ORPO, KTO.
  - RL para razonamiento, con recompensa automática: GRPO.
- **Modelos de razonamiento (RLM).** Combinan un LLM, RL y heurísticas de búsqueda, y razonan dentro de `<think>…</think>` antes de responder. Ejemplos: o1 y o3 de OpenAI, DeepSeek-R1, QwQ [C02 p. 30–31; S2 00:55:12, 01:00:21].
- **RAG.** Busca información externa antes de responder. Es complementario: no cambia los pesos [C02 p. 32; S2 01:02:04].

**DeepSeek-R1 y GRPO**, el núcleo de la clase 2 [S2 01:06:43–02:09:49]:

- **El modelo base.** Es DeepSeek-V3, de 671.000 millones de parámetros, con arquitectura de mezcla de expertos: solo se activan los expertos relevantes para cada token [S2 01:06:43, 02:03:48].
- **Las variantes.** Salieron R1-Zero, R1 y modelos destilados. R1 compite con OpenAI o1 y lo supera un poco en matemática y código [S2 01:36:30, 01:59:09].
  - Precisión sobre las notas de Gemini: según el paper de enero de 2025, R1-Zero sale de RL puro sobre V3-Base, sin SFT. El SFT con pocas cadenas de pensamiento (*cold start*) seguido de GRPO es lo que se hizo para R1.
- **Recompensa por reglas, no por red.** Exactitud del resultado más respeto del formato `<think>`. Se agregó una recompensa de consistencia de idioma porque el modelo mezclaba inglés y chino en una misma oración [S2 01:27:52, 01:39:52, 02:09:49].
- **Comportamiento emergente.** Sin programarlo, el modelo aprendió a corregirse dentro de su propio razonamiento [S2 02:00:39].
- **GRPO** (paper DeepSeekMath, 2024). Elimina el crítico de PPO y con eso ahorra cerca de la mitad de la memoria. Para cada pregunta genera G respuestas y normaliza la recompensa de cada una dentro del grupo. El objetivo combina el ratio recortado de PPO con una penalización KL, ponderada por β, contra el modelo de referencia [S2 01:46:08–01:56:32, 02:05:15–02:06:55]:

```latex
\hat{A}_i = \frac{r_i - \operatorname{mean}(r_1,\dots,r_G)}{\operatorname{std}(r_1,\dots,r_G)}, \qquad J_{GRPO} = \mathbb{E}\!\left[\frac{1}{G}\sum_{i=1}^{G} \min\!\big(\rho_i \hat{A}_i,\; \operatorname{clip}(\rho_i, 1\pm\varepsilon)\,\hat{A}_i\big)\right] - \beta\, D_{KL}(\pi_\theta \,\|\, \pi_{ref})
```

**Práctica: GRPO sobre Phi-3 mini** [S2 02:11:39–02:21:21; `src/rlhf/GRPO_Phi3_Razonamiento_v2.1.ipynb`]:

- **Configuración.** Corre en Colab con GPU T4, LoRA y Unsloth, sobre problemas de GSM8K. Usa 4 respuestas por pregunta, 200 pasos, learning rate 5e-6 y β = 0,1.
- **Recompensas.** Exactitud, formato (razonamiento y "La respuesta final es:") y longitud, que penaliza bloques muy cortos o muy largos.
- **Prueba.** Tres problemas, de manzanas, un tren y edades, cuyas respuestas esperadas son 12, 3 y 35.
- **Desafío opcional.** Comparar contra Phi-3 sin entrenar y contra Phi-4.

## MARL parte 1: agentes que comparten un entorno

En MARL varios agentes actúan en un mismo entorno. Para cada uno, los demás son parte del entorno, así que este deja de ser estacionario. La decisión central de diseño es cuánta información comparten durante el entrenamiento [C03 p. 2–4, 8; V10 00:16–01:45; V11 03:22–04:44; S3 00:44:45].

**Para qué.** El objetivo es que los agentes se adapten, colaboren o compitan con otros agentes o con humanos [C03 p. 3; V10 00:59–01:45]. Ejemplos de clase:

- Un almacén con un enjambre de robots. El de Ocado, en Reino Unido y Australia, usa un algoritmo determinista, no RL [V10 03:37–05:38].
- Intersecciones con vehículos autónomos y no autónomos [V10 05:51].
- Casas inteligentes que reparten el consumo de energía [V10 06:57].
- Un edificio en España gestionado con PPO multiagente [V10 08:16].
- Una autopista de EE. UU. con control de velocidad multiagente en funcionamiento [V10 02:40; `src/marl/control_velocidad_transito_real/`].

**Tipos de entorno** [C03 p. 4, 31; V10 08:36; V13 05:31–05:53]:

| Tipo | Recompensa | Ejemplo |
| --- | --- | --- |
| Cooperativo | Común: una victoria de uno es de todos | Robots de almacén |
| Competitivo | Suma cero: lo que gana uno lo pierde otro | Tenis, ajedrez |
| Mixto | Suma general: hay jugadas ganar/ganar y ganar/perder | Fútbol 2 contra 2 en Unity |
| Independiente | Individual, sin cooperar ni competir | Dos agentes con metas propias (ejemplo IQL) [V11 08:07] |

**Ejemplo de diseño: tres drones fotografían una finca.** Cada dron observa su posición, los obstáculos y su mapa de cobertura. Sus acciones son N, S, E, O y esperar. Las recompensas son [C03 p. 5–7; V11 00:00–01:59; S3 00:41:47]:

| Evento | Recompensa |
| --- | --- |
| Moverse a una celda no visitada | +1 |
| Chocar con un obstáculo u otro dron | −0,5 |
| Visitar una celda ya cubierta | −0,05 |
| Quedarse quieto | −0,1 |
| Cobertura completa (compartida por todos) | +100 |

**Arquitectura descentralizada** [C03 p. 8–9; V11 01:59–06:06]:

- **Cómo funciona.** Cada agente se entrena solo y no comparte nada. Es un sistema "egoísta".
- **Ventaja.** Es simple: Q-learning por agente y no hace falta hardware de comunicación.
- **Desventajas.** Un dron no distingue una celda libre de una que ya cubrió otro. Además, el entorno es **no estacionario**: lo aprendido deja de valer cuando aparece otro dron. Eso es el problema del **objetivo móvil** (*moving target*): se aprende igual, pero con mucho más entrenamiento.
- **Soluciones posibles.** Compartir el mapa de cobertura, a costa de hardware o software extra y de más complejidad [C03 p. 24, 26].

**IQL (Independent Q-Learning, 1993).** Es el primer algoritmo MARL y todavía se usa como línea de base. Cada agente tiene su propia tabla Q; el docente lo implementó desde cero porque no hay bibliotecas para IQL [C03 p. 10–14; V11 06:06–14:32; S3 00:46:06; `src/marl/marl_qlearning_coop_sin_com_01.ipynb`]:

- **El ejemplo.** Dos agentes, azul y verde, van a sus metas en una grilla de 5 × 5.
- **Hiperparámetros.** 500 episodios de 50 pasos, α = 0,1, γ = 0,95 y ε inicial 1. Entrena en unos 11 s.
- **Acciones.** Pueden ser sincrónicas (simultáneas) o asincrónicas (por turnos).
- **Evolución.** Su sucesor con redes es IPPO (2020), que pone un PPO por agente [V11 08:07; S3 00:46:06, 01:04:26].

**Arquitectura centralizada.** Los agentes vuelcan su experiencia (s, a, r, s') en un *buffer* común del que todos muestrean, así cada uno sabe cómo le fue a los otros [C03 p. 27; V11 14:32–15:41; S3 01:52:57]. **MAPPO** lleva la idea al actor-crítico: actores por agente y un **crítico centralizado** que ve la información de todos durante el entrenamiento [S3 01:06:23]. Es el esquema CTDE, entrenamiento centralizado con ejecución descentralizada, que reaparece en Dec-POMDP y en MARLadona.

**Bibliotecas** [C03 p. 15–23; V12; S3 00:50:38–00:59:42]:

- **RLlib** (sobre Ray) para los agentes. Entrena distribuido en *clusters*, ajusta hiperparámetros y despliega. Trae PPO, el más relevante, además de DQN, SAC, TD3, DDPG, IMPALA y APEX. Las políticas se configuran por agente; en el modo más básico cada uno aprende aislado, y hay variantes con comunicación parcial o total [S3 00:59:42].
- **PettingZoo** para los entornos. Usa una API como la de Gymnasium adaptada a varios agentes, es compatible con SB3 y RLlib y admite modo paralelo o por turnos. Sus familias:
  - *classic*: ta-te-tí, cuatro en línea, ajedrez.
  - Atari: Pong, Boxing.
  - *butterfly*: arqueros y caballeros contra zombis, entrenado con IPPO.
  - MPE: partículas con comunicación, como *simple spread* y *simple reference*.
  - SISL: Waterworld, Multiwalker y Pursuit.

**Waterworld** (SISL). Perseguidores que comen alimento verde y esquivan veneno rojo en un espacio [0, 1]² con inercia y colisiones [C03 p. 21–25; V12 10:53–14:28; `src/marl/marl_pettingzoo_rllib_waterworld_coop_sin_com_01.ipynb`]:

- Son 5 agentes con acción continua en 2D.
- Cada uno tiene 30 sensores LIDAR y una observación de 242 valores.
- Los episodios duran 500 pasos.
- En la versión cooperativa la recompensa se comparte, y se entrena con PPO de RLlib.
- La curva de aprendizaje parece estabilizarse en la iteración 50 o 55, pero sigue subiendo después. Conviene darle más tiempo.

**Juegos de Markov y juegos en forma extensiva** [C03 p. 28–30; V13 00:00–05:08; S3 01:56:16–01:58:13]:

- **Juego de Markov o estocástico.** Todos los agentes actúan a la vez, el sistema pasa a sₜ₊₁ y cada agente i recibe su recompensa Rⁱ, propia o compartida. Cada uno busca su política πᵢ, pero su valor depende de la política conjunta:

```latex
\pi(a \mid s) = \prod_{i \in N} \pi_i(a_i \mid s), \qquad V_i^{\pi} : S \to \mathbb{R}
```

- **Juego en forma extensiva.** Los agentes juegan por turnos, como en el ajedrez: la acción de uno condiciona la del siguiente. Es más realista que la simultaneidad. Se dibuja como un árbol que modela la información imperfecta, es decir, lo que cada agente no ve del otro (Zhang et al., 2021).

**Prácticas de la clase 3:**

- **Cajas cooperativas en Colab.** Dos agentes ubican cubos y evitan pozos, con disposición fija, agentes aleatorios o todo aleatorio [S3 00:08:56–00:17:04; `src/marl/iql_pushworld_3d_2.ipynb`].
  - Sin la recompensa intermedia por ubicar la caja, los agentes igual aprendieron, a pesar del horizonte largo [S3 01:15:48, 01:34:49].
  - Con la penalización por caer en −0,01, la recompensa subió a 21–23, contra 20 [S3 01:38:57].
  - En entornos cooperativos hay que comprobar que colaboren de verdad: a menudo un solo agente hace todo el trabajo [S3 01:40:40].
- **IPPO competitivo continuo.** Tarda unas 2 horas en entrenar. Apareció un comportamiento emergente: un agente se para detrás del cubo para bloquear al rival [S3 01:42:16–01:47:55; `src/marl/ippo_arena_3d_3.ipynb`].
- **Fútbol 2 contra 2.** Cada estudiante entrena dos equipos con hiperparámetros distintos, que quedan como archivos `.pt`, y los enfrenta en un partido a 5 goles. Se recomienda Kaggle para entrenamientos largos en segundo plano [S3 02:02:04–02:10:05; `src/marl/1_entrenamiento_futbol_2v2.ipynb`].
- **Aplicaciones comentadas.**
  - Un agente por cúbit para minimizar las operaciones *swap* en procesadores cuánticos [S3 00:18:41].
  - RL contra algoritmos evolutivos en la extracción de salmuera de litio [S3 00:34:22].
  - MAPPO para simular compras con bienes complementarios y sustitutos [S3 01:09:48].

## MARL parte 2: teoría de juegos y tipos de comportamiento

Con varios agentes no hay "la" política óptima: la mejor política de cada uno depende de las de los demás, que también aprenden. La teoría de juegos da los conceptos de solución: Nash para el mundo competitivo y Pareto para el cooperativo [C03b p. 4–12, 34; V14 01:57–02:22; S4 00:18:54].

**Teoría de juegos.** Empezó con von Neumann (1944); Nash (1950) la generalizó a puntos de equilibrio en juegos de N personas. Estudia cómo deciden agentes racionales cuando el resultado depende de lo que decidan los otros [C03b p. 2–6; V14 00:00–00:55]. La distinción clave es cuánto se ve del juego [C03b p. 7; V14 01:21–05:44; S4 00:17:27]:

- **Información perfecta.** Se ve todo el estado y la historia, como en el ajedrez; no se ve la estrategia del otro.
- **Información imperfecta.** Hay estados ocultos, como las cartas del rival en el truco o el póker. Lleva a modelos parcialmente observables.

**Equilibrio de Nash.** Ningún agente gana cambiando su estrategia de forma unilateral si los demás mantienen la suya. Formalmente, la política de cada agente es la mejor respuesta a las de los otros (−i) [C03b p. 9–12; V14 06:06–13:56; S4 00:18:54]:

```latex
\pi^{*} = (\pi_1^{*}, \dots, \pi_N^{*}) \;:\; V_i(\pi_i^{*}, \pi_{-i}^{*}) \ge V_i(\pi_i, \pi_{-i}^{*}) \quad \forall i \in N,\; \forall \pi_i
```

- **El ejemplo de clase.** Tres empresas de celulares fijan precio sin colusión. Si una lo sube pierde clientes y si lo baja pierde margen. En equilibrio, a ninguna le conviene moverse si las otras no se mueven [C03b p. 9; V14 06:06–08:22].
- **Qué es y qué no es.** No es el mejor resultado posible sino "el mejor teniendo en cuenta a los demás" [V14 13:03–13:56].
- **Casos particulares.** Con dos agentes en suma cero, el equilibrio es la estrategia minimax. Los algoritmos de referencia son Minimax-Q y Nash-Q learning [V14 00:40, 11:10].
- **En MARL.** Se busca la "multipolítica": el conjunto de estrategias de explotabilidad casi nula [C03b p. 11].

**Dilema del prisionero** [C03b p. 13–14, 34–35; V15; S4 00:20:21–00:24:44]. Los prisioneros A y B no pueden coordinarse:

|  | B calla | B confiesa |
| --- | --- | --- |
| **A calla** | 1 y 1: Pareto óptimo, inestable | A 10, B 0 |
| **A confiesa** | A 0, B 10 | 5 y 5: equilibrio de Nash puro |

Las penas están en años en la diapositiva y en meses en el video. Confesar es mejor para cada uno haga lo que haga el otro, así que (confiesa, confiesa) es el **atractor**: el estado hacia el que el sistema tiende desde cualquier condición inicial. Es estable pero ineficiente. (Calla, calla) es eficiente y Pareto óptimo, pero inestable: requiere comunicación y confianza.

**Comportamiento cooperativo y Dec-POMDP.** En RL de un agente la recompensa es un escalar; en MARL es un vector, uno por agente, salvo que sea cooperativo y todos compartan la misma [C03b p. 17–18]. Un **POMDP** agrega observaciones Ω y una función de observación O al MDP; un **Dec-POMDP** lo hace por agente [C03b p. 19–22; V16; S4 00:42:00–00:43:42]:

```latex
\text{Dec-POMDP} = \langle I, S, \{A_i\}, T, \{R_i\}, \{\Omega_i\}, O, \gamma \rangle, \quad T(s,a,s') = P(s' \mid s, a), \quad O(o, s', a) = P(o \mid s', a)
```

Tiene tres características: es parcialmente observable (cada dron ve solo su parcela), descentralizado (no hay un controlador que dicte las acciones) e interdependiente [C03b p. 20]. En clase se lo explicó con un equipo de fútbol: se entrena centralizado, con el director técnico, y se juega descentralizado, cada jugador con lo que ve [S4 00:42:00]. Es el CTDE de MAPPO. Precisión: en V16 00:22 "descentralizado" se describe como "cada agente busca su propio beneficio". En el Dec-POMDP estándar la recompensa es común y lo descentralizado son la observación y la decisión.

**Optimización multiobjetivo y Pareto** [C03b p. 23–35; V17; S4 00:50:05–00:52:47]:

- **Por qué aparece.** Con varios agentes el problema es multiobjetivo. Dos funciones a minimizar no tienen un mínimo común, sino un rango de compromisos [V17 00:00–01:47].
- **Dominancia.** Una solución domina a otra si es igual o mejor en todos los objetivos y estrictamente mejor en al menos uno. Es una relación de orden parcial [C03b p. 27–28; V17 05:58].
- **Frente de Pareto.** Es el conjunto de soluciones no dominadas: un conjunto de puntos, no una curva [C03b p. 26; S4 00:52:47].
- **Eficiencia de Pareto.** Ningún agente puede mejorar sin empeorar a otro. Una política es Pareto-óptima si desviarse empeora al menos a un agente [C03b p. 32–33; V17 08:14–08:56].
- **Pareto contra Nash.** Pareto es el resultado cooperativo, con comunicación y confianza; Nash es el competitivo, sin ellas [C03b p. 34–35].
- **Uso actual.** Las comparativas de LLMs se grafican como frente de Pareto entre costo por tarea e índice de inteligencia [S4 01:04:12].

**Comportamiento competitivo** [C03b p. 36–44; V18; S4 01:26:04–01:43:04]:

| Escenario | Idea | Entornos y bibliotecas |
| --- | --- | --- |
| Suma cero | La victoria de uno es la derrota del otro | Ajedrez, Go, SMAC; PettingZoo, OpenSpiel, MAgent, PyMARL |
| Competencia pura por recursos | Recolectar recursos escasos | Harvest, MAgent, Melting Pot |
| Cazador único o botín único | El primero se lleva todo | Pursuit, Melting Pot |
| Ambientes de eliminación | Sobrevive el último | [V18 03:59] |
| Adversarial parcialmente observable | Información oculta; en *Hide and Seek* de OpenAI emergen rampas y bloqueos | OpenSpiel, RLlib [S4 01:32:31] |
| Asimétrica | Roles con habilidades distintas: arqueros, caballeros, zombis | [C03b p. 42; S4 01:35:46] |
| Multietapa | Rondas con alianzas y traiciones, como Diplomacia o Risk | OpenSpiel *negotiation* |
| Con manipulación del entorno | Los agentes cambian el entorno a su favor, como los pistones que mueven una pelota | [S4 01:41:31] |

**Comportamiento mixto.** Se coopera y se compite a la vez; las recompensas son de suma general [C03b p. 45–61; V19; S4 01:44:38–01:56:44]:

- **Negociación y comercio.** En el entorno *gather* de MAgent2 la comida necesita 5 ataques para consumirse. Los agentes coordinan mientras hay comida y se atacan cuando escasea [C03b p. 46–47; V19 00:00].
- **Subastas** de primer y segundo precio en OpenSpiel [C03b p. 48–49; V19 02:39].
- **Juegos sociales con reputación.** Cooperar o engañar, castigar al egoísta; se estudian con Melting Pot (Leibo et al., 2021) [C03b p. 50–51; V19 03:52, 06:25].
- **Recursos compartidos.** Cruces sin semáforo y `simple_spread` de PettingZoo, que da recompensa global por cubrir puntos y −1 por choque [C03b p. 52–53; V19 07:15].
- **Caza del ciervo (*stag hunt*).** Tiene dos equilibrios puros, (ciervo, ciervo) óptimo y (liebre, liebre) seguro, y un equilibrio mixto inestable entre ellos. A diferencia del dilema del prisionero, acá sí es racional cooperar si se cree que el otro coopera [C03b p. 54–56; V19 09:33; S4 01:48:56; `src/marl/stag_hare_01.ipynb`].
- **Entrega en red.** Ruteo de paquetes o *delivery*, con la biblioteca de tránsito SUMO a escala macro, micro y submicro [C03b p. 57–58; S4 01:55:18].
- **Coaliciones y presa-depredador.** Los perseguidores cooperan entre sí y compiten con la presa [C03b p. 59–61; V19 13:56, 17:41; S4 01:56:44].

**El paper MARLadona (2025), fútbol de robots** [S4 02:10:47–02:32:48]:

- **Arquitectura.** Partidos 3 contra 3 entrenados con PPO. Las posiciones, velocidades y orientaciones se comprimen con *embeddings* en un vector latente, y se entrena con CTDE: un crítico compartido en el entrenamiento y agentes independientes en la inferencia.
- **Resultado.** Gana cerca del 70 % de los partidos contra el equipo de referencia Helios, entrenado en una RTX 2060.
- **Comportamiento emergente.** Aprende roles sin que se los programen: arquero, gambeta, pases. Además generaliza a 5 contra 5 y 11 contra 11.
- **Simulador.** El paper usa Isaac Sim; hoy se recomienda Isaac Lab.

## Lo que falta del programa: algoritmos MARL, control continuo e imitación

Según el cronograma faltan los algoritmos MARL (la próxima clase arranca con IQL e IPPO), TD3, SAC y aprendizaje por imitación con GAIL [S1 00:15:38; S4, "Próximos temas"]. Esta sección los resume desde las diapositivas de la edición anterior, que todavía no tienen video ni clase en esta cursada; conviene revisarla cuando se den.

**Algoritmos MARL** [D08]. El problema de fondo es el **crédito**: con muchos agentes, el gradiente de política se vuelve ruidoso y no se sabe a quién atribuir un buen o mal resultado [D08 p. 20].

| Algoritmo | Año | Tipo | Idea |
| --- | --- | --- | --- |
| IQL | 1993 | Independiente | Una tabla o red Q por agente. Es simple, pero falla si hace falta cooperar [D08 p. 4–14] |
| MADDPG | 2017 | Mixto | CTDE: el crítico de cada agente ve observaciones y acciones de todos, y así el entorno deja de parecer no estacionario. Usa ensambles de políticas en competencia [D08 p. 15–29] |
| VDN | 2018 | Cooperativo | Q del equipo = suma de las Q individuales. El control centralizado no escala y genera el "agente perezoso" [D08 p. 30–40] |
| COMA | 2018 | Cooperativo | Crítico centralizado con línea de base contrafactual: qué habría pasado si solo ese agente hubiera actuado distinto [D08 p. 41–48] |
| QTRAN | 2019 | Cooperativo | Transforma las Q individuales en una global con una red sin restricciones [D08 p. 49–50] |
| QMIX | 2020 | Cooperativo | Mezcla las Q individuales con una red no lineal y monótona, más flexible que VDN [D08 p. 51] |
| ROMA | 2020 | Cooperativo | Roles emergentes [D08 p. 52] |
| MAPPO | 2022 | Mixto | Un PPO "entrenador" para agentes clon, simple y escalable [D08 p. 53; S3 01:06:23] |

```latex
\text{VDN: } Q_{tot}(\mathbf{s}, \mathbf{a}) = \sum_{i=1}^{N} Q_i(o_i, a_i), \qquad \text{QMIX: } Q_{tot} = f_{mix}(Q_1, \dots, Q_N; s), \;\; \frac{\partial Q_{tot}}{\partial Q_i} \ge 0
```

La monotonía de QMIX garantiza que, si cada agente elige su mejor acción individual, el equipo elige la mejor acción conjunta.

**Control continuo: DDPG, TD3 y SAC.** Los tres son actor-críticos *off-policy* con *replay buffer* y redes objetivo, a diferencia de PPO, que es *on-policy*.

|  | DDPG (2016) | TD3 (2018) | SAC (2018) |
| --- | --- | --- | --- |
| Actor | Determinista, μ(s) | Determinista | Estocástico |
| Exploración | Ruido Ornstein-Uhlenbeck o gaussiano sumado a la acción | Ruido en la acción | Entropía máxima, con temperatura α |
| Críticos | 1 | 2; usa el mínimo (*clipped double Q*) | 2, como TD3 |
| Problema que ataca | Acciones continuas, como un brazo robótico | La sobreestimación de Q en DDPG | La inestabilidad de DDPG y la sensibilidad a hiperparámetros |
| Fuente | [D03; PR p. 2] | [D09 p. 2–7] | [D10 p. 2–5] |

- **Redes objetivo con Polyak.** DDPG introduce la actualización suave target ← τ·param + (1 − τ)·target, que también usan TD3 y SAC [D03; D10 p. 9].
- **Las tres mejoras de TD3** (Fujimoto et al.) [D09 p. 5–7]:
  1. Dos críticos, tomando el menor valor.
  2. Actor retrasado: por ejemplo, 2 actualizaciones del crítico por cada una del actor.
  3. Suavizado de la política objetivo: ruido recortado en a'.

```latex
y = r + \gamma \min_{j=1,2} Q'_{j}\big(s', \, \mu'(s') + \operatorname{clip}(\epsilon, -c, c)\big)
```

- **SAC** (Haarnoja et al.). Maximiza la recompensa más la entropía de la política, con la analogía del "chef innovador". En la diapositiva supera a DDPG, PPO y TD3 en MuJoCo. En SB3 importan `learning_starts`, `tau`, `train_freq` y `gradient_steps`: por ejemplo, entrenar cada 4 pasos del entorno con 1 o 5 minilotes [D10 p. 2–11; `src/sac_gymnasium_sb3/`].

```latex
J(\pi) = \sum_t \mathbb{E}_{(s_t,a_t)\sim\pi}\big[ r(s_t,a_t) + \alpha\, \mathcal{H}(\pi(\cdot \mid s_t)) \big]
```

**Aprendizaje por imitación (IL)** [D11]. Hay tres familias [D11 p. 3–4]:

- **Clonación de comportamiento.** Aprende la política de forma supervisada desde las demostraciones.
- **RL inverso (IRL; Russell, 1998).** Infiere la recompensa observando al experto. La técnica básica es Feature Expectation Matching (Ng et al., 2000): igualar las expectativas de características hasta un umbral ε [D11 p. 5–18; `src/imitation_learning/irl_igualacion_expectativas_caracteristicas_01.ipynb`].
- **Minimización de divergencia con GAN: GAIL** (Ho et al., 2016). Un discriminador D(s, a) estima la probabilidad de que el par venga del experto, y la política, entrenada con PPO, aprende a engañarlo sin ver nunca la recompensa real [D11 p. 19–23; `src/imitation_learning/gail_cartpole_01.ipynb`].

```latex
\min_{\pi} \max_{D} \; \mathbb{E}_{\pi_E}\big[\log D(s,a)\big] + \mathbb{E}_{\pi}\big[\log(1 - D(s,a))\big] - \lambda H(\pi)
```

En el ejemplo de la diapositiva, el aprendiz pasa de una recompensa de unos 23 a 352,8 frente a 431,8 del experto. El techo de GAIL es la calidad de las demostraciones [D11 p. 34–41].

## Evaluación: desafío y trabajo práctico

A la última clase (12/11) se aprueba con **un solo trabajo práctico obligatorio** o con el **desafío**, que aprueba la materia en forma directa. La fecha límite única de cualquiera de los dos es el **13/12/2026** [DP; S1 00:25:01; S4 01:59:48]. Las reglas cambiaron a lo largo de la cursada:

| Clase | Qué se anunció |
| --- | --- |
| S1 (22/10) | Opción 1: un desafío abierto con simuladores, validado antes por correo. Opción 2: tres TPs más teóricos. Sin entregas parciales; autoevaluaciones opcionales [S1 00:20:29–00:26:41] |
| S2 (29/10) | El entrenamiento GRPO de Phi-3 y su comparación con Phi-3 original y Phi-4 sirve como desafío para aprobar antes [S2 02:21:21, 02:27:02] |
| S3 (05/11) | Los TPs bajan a dos: robótica, con un brazo de Gymnasium Robotics que debe alcanzar un objetivo, y MARL [S3 02:10:05–02:11:41] |
| S4 (12/11) | Solo el TP1 es obligatorio. El docente enviará los detalles por correo [S4 01:59:48–02:09:17] |

**Opciones del TP único** [S4 02:02:57–02:09:17]:

1. **Fútbol multiagente** con IQL, PPO, QMIX o VDN. IQL no garantiza coordinación y PPO es más estable.
2. **Brazo robótico** que mueve una pieza, con PPO, SAC o TD3. También vale corregir y mejorar el algoritmo provisto con IQL e IPPO.
3. **Desafío libre** sobre un entorno de interés propio. No se busca la perfección sino documentar con honestidad lo que se encontró: comparar contra líneas de base, variar semillas y reportar también los resultados negativos.

**Requisitos del desafío** [DP; S1 02:15:59–02:20:45]:

- **El código.** Un script en Python, idealmente ejecutable en Google Colab, que resuelva un problema real con PPO, RLHF, MARL, TD3, SAC o IL. Puede usar bibliotecas de entornos o un entorno propio, y tiene que funcionar; si falla, se pide la corrección.
- **El informe.** Un PDF de al menos 3 carillas con lo más relevante del código, el problema, cómo se abordó y los inconvenientes encontrados con su solución. Debe incluir la URL del repositorio.
- **Los gráficos.** Al menos 2 de convergencia (recompensa por episodio o paso; se puede suavizar con media móvil) y una comparación de al menos 2 agentes: PPO contra SAC, TD3 contra TD3 con otros hiperparámetros, etc.
- **Grupos y entrega.** De 1 a 4 integrantes; se sube al campus de la FIUBA.
- **Ideas que dio el docente.** Mejorar un trabajo previo, enjambres con MARL, IL combinado con RL, datasets sintéticos de preferencias para RLHF, o un robot real como el Go2.

**Cómo se conecta con los temas.** Las dos opciones del TP reutilizan código de la cursada. El fútbol parte de `src/marl/1_entrenamiento_futbol_2v2.ipynb` y `2_inferencia_partido_futbol.ipynb`, con IQL, IPPO y MAPPO. El brazo robótico se resuelve con PPO, SAC o TD3; las bases están en `src/ppo/`, `src/sac_gymnasium_sb3/` y `src/ddpg/`. Para entrenamientos largos se recomendó Kaggle en lugar de Colab [S3 02:08:41].

## Glosario

Cada término remite a su fuente principal; las fórmulas están en la sección de cada tema.

| Término | En una línea | Fuente |
| --- | --- | --- |
| Ventaja A(s, a) | Cuánto mejor fue la acción que lo esperado en ese estado (Q − V) | C01 p. 13–14 |
| GAE | Ventaja como suma de errores TD descontados por γλ; λ regula sesgo contra varianza | C01 p. 14; V01 15:31 |
| Objetivo sustituto L | Mejora estimada de la política nueva con datos de la vieja: rₜ · Â | C01 p. 16–18 |
| Muestreo por importancia | Cociente πθ / π\_old para evaluar una política con datos de otra | C01 p. 17; V01 20:31 |
| Región de confianza | Restricción KL(π\_old ‖ πθ) ≤ δ sobre el paso | C01 p. 8, 21 |
| Matriz de Fisher | Aproximación al hessiano de la KL que pondera el paso en TRPO | C01 p. 21; V01 22:54 |
| Gradiente conjugado | Método de segundo orden que resuelve F x = g sin invertir F | C01 p. 22–23 |
| PPO-Clip | Recorta rₜ a [1−ε, 1+ε] y toma el mínimo con el término sin recortar | C01 p. 31 |
| Entropía H(π) | Aleatoriedad de la política; se suma a la pérdida para explorar (c₂) | D01 p. 14 |
| Sim-to-real | Pasar del simulador al robot: aleatorización del dominio y control de frecuencia de 20 ms | C01 p. 41 |
| SFT | Ajuste supervisado con respuestas escritas por humanos | C02 p. 7 |
| Modelo de recompensa (RM) | Red que predice la preferencia humana a partir de rankings | C02 p. 8 |
| *Alignment tax* | Desempeño que se pierde al alinear; PPO-ptx lo mitiga | C02 p. 15, 22 |
| RLAIF | RLHF con un LLM juez en lugar de humanos (Constitutional AI) | C02 p. 27–28; V09 |
| DPO | Optimiza las preferencias sin RM ni RL | C02 p. 29 |
| RLOO | REINFORCE con línea de base del promedio de las otras k − 1 muestras | C02 p. 25; S2 00:48:41 |
| GRPO | PPO sin crítico: ventaja normalizada dentro de un grupo de G respuestas, con KL a la referencia | S2 01:46:08, 02:05:15 |
| No estacionariedad | Los otros agentes aprenden y cambian el entorno que ve cada uno | C03 p. 26; V11 03:22 |
| Objetivo móvil | Lo que un agente aprendió deja de valer porque los demás cambiaron | V11 04:29 |
| CTDE | Entrenamiento centralizado y ejecución descentralizada: MAPPO, MADDPG, Dec-POMDP | S3 01:06:23; S4 00:42:00; D08 p. 21 |
| Juego de Markov | MDP con N agentes que actúan a la vez y política conjunta ∏ πᵢ | C03 p. 28; V13 00:00 |
| Juego en forma extensiva | Los agentes juegan por turnos; árbol con información imperfecta | C03 p. 29–30; V13 02:34 |
| Equilibrio de Nash | Nadie gana desviándose solo; cada política es la mejor respuesta a las demás | C03b p. 12; V15 03:54 |
| Atractor | Estado al que tiende el sistema desde cualquier inicio | C03b p. 14; V15 03:12 |
| Frente de Pareto | Conjunto de soluciones no dominadas | C03b p. 26–33; S4 00:52:47 |
| Dec-POMDP | POMDP con N agentes, observaciones locales y sin controlador central | C03b p. 19–22 |
| Model-free / model-based | Sin conocer P(s'\|s, a), por prueba y error / conociendo o infiriendo P, lo que permite planificar | S4 00:28:14, 00:38:29 |

## Fuentes

Todas son archivos locales del proyecto `RL2/`. Los transcripts de los videos los generó Cohere Transcribe y las notas de las clases sincrónicas, Gemini; las dos son automáticas y pueden equivocar términos.

**Videos grabados** (`cursada/<archivo>.mp4`; transcripts en `cursada/transcripts/`):

| Código | Tema | Duración | Archivo |
| --- | --- | --- | --- |
| V01 | TRPO | 26:05 | `rl2_trpo_video_01` |
| V02 | PPO | 06:38 | `rl2_ppo_video_02` |
| V03 | Ejemplo de PPO | 02:59 | `rl2_ejemplo_ppo_video_03` |
| V04 | Ejemplo real de PPO (Go2) | 07:35 | `rl2_ejemplo_real_ppo_video_04` |
| V05 | Pipeline de RLHF con PPO | 03:21 | `rl2_pipeline_rlhf_con_ppo_video_05` |
| V06 | RLHF: teoría | 15:03 | `rl2_rlhf_teoria_video_06` |
| V07 | Métricas en RLHF | 08:55 | `rl2_metricas_en_rlhf_video_07` |
| V08 | Resultados de RLHF | 02:18 | `rl2_resultados_rlhf_video_08` |
| V09 | RLAIF | 02:48 | `rl2_rlaif_video_09` |
| V10 | MARL: introducción | 11:05 | `rl2_marl_introduccion_video_10` |
| V11 | MARL: arquitecturas | 15:51 | `rl2_marl_arquitecturas_video_11` |
| V12 | MARL: bibliotecas | 15:19 | `rl2_marl_bibliotecas_video_12` |
| V13 | MARL: juegos de Markov y extensivos | 06:15 | `rl2_marl_juegos_markov_extensivos_video_13` |
| V14 | Teoría de juegos y Nash | 14:24 | `rl2_marl_teoria_juegos_equil_nash_video_14` |
| V15 | Dilema del prisionero | 05:35 | `rl2_marl_dilema_prisionero_video_15` |
| V16 | Dec-POMDP | 03:00 | `rl2_marl_dec_pomdp_video_16` |
| V17 | Optimización multiobjetivo | 11:34 | `rl2_marl_optimizacion_multiobj_video_17` |
| V18 | Comportamiento competitivo | 10:26 | `rl2_marl_comportamiento_competitivo_video_18` |
| V19 | Comportamiento mixto | 18:12 | `rl2_marl_comportamiento_mixto_video_19` |

**Clases sincrónicas** (`Transcripts clase sync/`, notas y transcripción de Gemini en .docx):

- S1: 22/10/2026, "Aprendizaje por refuerzo II (1\_8)".
- S2: 29/10/2026, "(2\_8)".
- S3: 05/11/2026, "(3\_8)".
- S4: 12/11/2026, "(4\_8)".

**Diapositivas de esta cursada** (`cursada/`):

- C01 `uba-2026-mia-ar2-01.pdf`: TRPO y PPO.
- C02 `-02.pdf`: RLHF.
- C03 `-03.pdf`: MARL parte 1.
- C03b `-03b.pdf`: MARL parte 2.
- DP `-dp.pdf`: consigna del desafío.

**Diapositivas de la edición anterior** (`docs/uba-2026-mia-ar2-*.pdf`):

- D00 presentación.
- D01 variantes de actor-crítico.
- D03 DDPG.
- D04 TRPO y PPO.
- D05 RLHF.
- D06 y D07 MARL.
- D08 algoritmos MARL.
- D09 TD3.
- D10 SAC.
- D11 aprendizaje por imitación.
- Programa (PR): `docs/programa-ar2-uba.pdf`.

**Código de la materia** (`src/`): `ppo/`, `rlhf/`, `marl/`, `sac_gymnasium_sb3/`, `ddpg/`, `imitation_learning/`.

**Papers centrales**, citados en las diapositivas: Schulman et al. 2015 (TRPO) y 2016 (GAE); Schulman et al. 2017 (PPO); Ouyang et al. 2022 (InstructGPT); Rafailov et al. 2023 (DPO); Zhang, Yang y Başar 2021 (revisión de MARL); Fujimoto et al. 2018 (TD3); Haarnoja et al. 2018 (SAC); Ho y Ermon 2016 (GAIL) [PR p. 3–5; C01 p. 43; C02 p. 34].
