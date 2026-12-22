import requests
import vk_api
import os
import random
import sys
import time
import logging

from dotenv import load_dotenv

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s, %(levelname)s, %(message)s, %(name)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

load_dotenv()

PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


def check_tokens():
    """Проверяет доступность переменных окружения."""
    # Список обязательных переменных
    variables = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'VK_TOKEN': VK_TOKEN,
        'VK_USER_ID': VK_USER_ID
    }
    for var_name, value in variables.items():
        if not value:
            logging.critical(
                f'Отсутствует обязательная переменная окружения: {var_name}'
            )
            return False

    return True


def send_message(vk, message):
    """Отправка сообщения."""
    try:
        vk.messages.send(
            user_id=os.environ['VK_USER_ID'],
            message=message,
            random_id=random.randint(0, 100000)
        )
        logging.debug(f'Бот отправил сообщение: "{message}"')
        return True

    except Exception as e:
        logging.error(f'Сбой при отправке сообщения в VK: {e}')
        return False


def get_api_answer(timestamp):
    """Получение ответа от API."""
    try:
        response = requests.get(
            ENDPOINT,
            headers=HEADERS,
            params={'from_date': timestamp},
            timeout=10
        )
    except requests.RequestException as error:
        logging.error(f'Ошибка при запросе к API: {error}')
        return None

    if response.status_code != 200:
        raise requests.HTTPError(
            f'API вернул код {response.status_code}'
        )

    return response.json()


def check_response(response):
    """Проверка ответа API."""
    if not isinstance(response, dict):
        logging.error('Ответ API должен быть словарём')
        raise TypeError('Ответ API должен быть словарём')

    if 'homeworks' not in response:
        logging.error('В ответе API отсутствует ключ homeworks')
        raise KeyError('В ответе API отсутствует ключ homeworks')

    if not isinstance(response['homeworks'], list):
        logging.error('Поле homeworks должно содержать список')
        raise TypeError('Поле homeworks должно содержать список')

    for homework in response['homeworks']:
        if not isinstance(homework, dict):
            logging.error(
                'Данные домашней работы имеют неверный формат'
            )
            return False

        required_fields = [
            'date_updated',
            'homework_name',
            'id', 'lesson_name',
            'reviewer_comment',
            'status']
        for field in required_fields:
            if field not in homework:
                logging.error(
                    f'Отсутствует обязательное поле в домашней работе: {field}'
                )
                return False

        valid_statuses = [
            'approved',
            'reviewing',
            'rejected'
        ]
        if homework['status'] not in valid_statuses:
            logging.error(
                f'Неожиданный статус домашней работы: {homework["status"]}'
            )
            return False

    # Все проверки пройдены:
    return True


def parse_status(homework):
    """Обработка статусов."""
    if 'homework_name' not in homework:
        raise KeyError(
            'В ответе API отсутствует ключ homework_name'
        )

    if 'status' not in homework:
        raise KeyError(
            'В ответе API отсутствует ключ status'
        )

    status = homework['status']

    if status not in HOMEWORK_VERDICTS:
        raise ValueError(
            f'Получен неизвестный статус домашней работы: {status}'
        )

    verdict = HOMEWORK_VERDICTS[status]

    return (
        f'Изменился статус проверки работы '
        f'"{homework["homework_name"]}". {verdict}'
    )


def main():
    """Основная логика работы бота."""
    # Проверяем переменные окружения при запуске
    if not check_tokens():
        sys.exit(1)

    # Создаем сессию для бота
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())

    last_error = [None]

    while True:
        try:
            # Получаем ответ API
            api_response = get_api_answer(timestamp)
            if api_response is None:
                error_message = 'Не удалось получить корректный ответ от API'

                if last_error[0] != error_message:
                    send_message(vk, error_message)

                last_error[0] = error_message
                time.sleep(RETRY_PERIOD)
                continue
            # Проверяем ответ API
            if not check_response(api_response):
                error_message = 'Получен некорректный ответ от API'

                if last_error[0] != error_message:
                    send_message(vk, error_message)

                last_error[0] = error_message
                time.sleep(RETRY_PERIOD)
                continue

            last_error[0] = None

            timestamp = api_response['current_date']

            if not api_response['homeworks']:
                logging.debug('В ответе API нет новых статусов')

            # Обрабатываем каждую домашнюю работу и отправляем сообщение в VK
            for homework in api_response['homeworks']:
                message = parse_status(homework)
                send_message(vk, message)

            time.sleep(RETRY_PERIOD)

        except Exception as error:
            error_message = (
                f'Сбой в работе программы: {error}'
            )
            logging.error(error_message)

            if last_error[0] != error_message:
                send_message(vk, error_message)

            last_error[0] = error_message

            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
