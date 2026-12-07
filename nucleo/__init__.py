"""Núcleo de regras do controle de faturas.

Este pacote é Python puro, sem Django: contém as regras que precisam estar
certas antes de qualquer tela (valores, interpretação do texto, categorias,
ciclos de fatura e parcelas). O site vai usar estas funções, e os testes
garantem que os cálculos continuem corretos a cada mudança.
"""
